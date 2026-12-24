#!/usr/bin/env python3
"""Discover potentially relevant public DIO/ODI evidence across web and scholarly indexes.

This collector is intentionally review-only. Search results are leads, not verified
evidence, and this script never writes to canonical registries or the SCF event feed.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import ipaddress
import json
from email.utils import parsedate_to_datetime
import os
import re
import socket
import ssl
import sys
import time
import unicodedata
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

try:
    from scripts import scf_query_rotation, bing_webmaster_backlinks, brave_admin_usage
except ModuleNotFoundError:  # direct execution from the scripts/ directory
    import scf_query_rotation
    import bing_webmaster_backlinks
    import brave_admin_usage
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
TAVILY_ENDPOINT = "https://api.tavily.com/search"
BRAVE_SEARCH_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"
FIRST_PARTY_DOMAIN = "danielberanek.cz"
OPENALEX_ENDPOINT = "https://api.openalex.org/works"
CROSSREF_ENDPOINT = "https://api.crossref.org/works"
USER_AGENT = "DIO-ODI-SCF-Discovery/0.1 (+https://vocab.danielberanek.cz/)"
MAX_RESPONSE_BYTES = 12_000_000
TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid"}

BRAVE_SEARCH_RESUMES_ON = date(2027, 1, 1)
BRAVE_SEARCH_TIMEZONE = ZoneInfo("Europe/Prague")


def brave_search_is_paused(today: date | None = None) -> bool:
    """Block billable Brave Search calls through 2026-12-31 in Prague local time."""
    current_date = today or datetime.now(BRAVE_SEARCH_TIMEZONE).date()
    return current_date < BRAVE_SEARCH_RESUMES_ON
DOI_RE = re.compile(r"(?<![\w])10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)
ARXIV_ID_RE = re.compile(r"^(\d{4}\.\d{4,5})(?:v\d+)?$", re.IGNORECASE)
ARXIV_LABELLED_RE = re.compile(r"\barxiv\s*:\s*(\d{4}\.\d{4,5})(?:v\d+)?\b", re.IGNORECASE)
ARXIV_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?arxiv\.org/(?:abs|pdf|html|format|audio)/(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
ARXIV_DOI_RE = re.compile(r"\b10\.48550/arxiv\.(\d{4}\.\d{4,5})(?:v\d+)?\b", re.IGNORECASE)


class DiscoveryError(RuntimeError):
    """Raised when a configured discovery source cannot be read reliably."""

    def __init__(self, message: str, *, status_code: int | None = None, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


def stable_fingerprint(value: Any) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def ascii_fold(value: str) -> str:
    """Fold diacritics for matching transliterated profile handles and URL slugs."""
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalise_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", decomposed)).strip()


def noncanonical_concept_anchors(
    concept_anchors: list[str], keywords: dict[str, Any]
) -> list[str]:
    """Find anchors absent from the canonical grammar and its explicit short forms."""
    canonical_terms = {
        normalise_text(term)
        for chunk in keywords.get("chunks", {}).values()
        if isinstance(chunk, dict)
        for term in chunk.get("terms", [])
        if isinstance(term, str)
    }
    # The canonical keyword block retains its K6 geometry label; discovery uses
    # the shorter human-facing name "Semantic Connectome".
    aliases = {"semantic connectome": "k6 semantic connectome"}
    return [
        anchor for anchor in concept_anchors
        if normalise_text(anchor) not in canonical_terms
        and aliases.get(normalise_text(anchor), normalise_text(anchor)) not in canonical_terms
    ]


def normalise_url(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        parsed = urlparse(value.strip())
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
            return ""
        host = (parsed.hostname or "").casefold()
        port = parsed.port
    except ValueError:
        # Malformed ports and bracketed hosts are retained by the calling
        # review queue as invalid URLs instead of aborting the whole run.
        return ""
    if not host:
        return ""
    if host.startswith("www."):
        host = host[4:]
    netloc = host if port is None or (parsed.scheme == "https" and port == 443) or (
        parsed.scheme == "http" and port == 80
    ) else f"{host}:{port}"
    query = [
        (key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
        if key.casefold() not in TRACKING_PARAMS
        and not key.casefold().startswith("utm_")
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((
        parsed.scheme.casefold(), netloc, path, "", urlencode(query, doseq=True), ""
    ))


def identifiers_from_url(value: str) -> tuple[list[str], list[str]]:
    """Infer identifiers only when the URL itself identifies the returned object."""
    clean = normalise_url(value)
    if not clean:
        return [], []
    parsed = urlparse(clean)
    host = (parsed.hostname or "").casefold()
    path = parsed.path or ""
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    dois: set[str] = set()
    arxiv_ids: set[str] = set()
    if host in {"doi.org", "dx.doi.org"}:
        dois.update(extract_dois(path))
        arxiv_ids.update(extract_arxiv_ids(path))
    elif host == "zenodo.org" or host.endswith(".zenodo.org"):
        match = re.search(r"/records/(\d+)(?:/|$)", path)
        if match:
            dois.add(f"10.5281/zenodo.{match.group(1)}")
    elif host == "figshare.com" or host.endswith(".figshare.com"):
        match = re.search(r"/articles/(?:[^/]+/)*(\d+)(?:/|$)", path)
        if match:
            dois.add(f"10.6084/m9.figshare.{match.group(1)}")
    elif host.endswith("ssrn.com"):
        abstract_id = query.get("abstract_id") or query.get("abstractid")
        if not abstract_id:
            match = re.search(r"/(?:Delivery|papers)\.cfm/(\d+)", path, re.IGNORECASE)
            if match:
                abstract_id = match.group(1)
        if abstract_id and abstract_id.isdigit():
            dois.add(f"10.2139/ssrn.{abstract_id}")
    elif host == "arxiv.org" or host.endswith(".arxiv.org"):
        match = ARXIV_URL_RE.search(clean)
        if match:
            arxiv_id = match.group(1).casefold()
            arxiv_ids.add(arxiv_id)
            dois.add(f"10.48550/arxiv.{arxiv_id}")
    return sorted({item.casefold() for item in dois}), sorted(arxiv_ids)


def resolve_work_title(title: str, title_to_work: dict[str, str]) -> tuple[str | None, float]:
    """Resolve exact or near-identical indexed title variants without guessing across ties."""
    normalised = normalise_text(title)
    if not normalised:
        return None, 0.0
    exact = title_to_work.get(normalised)
    if exact:
        return exact, 1.0
    scored = sorted(
        (
            (SequenceMatcher(None, normalised, known_title).ratio(), work_id)
            for known_title, work_id in title_to_work.items()
        ),
        reverse=True,
    )
    if not scored:
        return None, 0.0
    best_score, best_work = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0
    if best_score >= 0.86 and best_score - second_score >= 0.06:
        return best_work, best_score
    return None, best_score


def extract_dois(*values: Any) -> list[str]:
    found: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        for match in DOI_RE.findall(value):
            doi = match.rstrip(".,;:)]}>").casefold()
            doi = re.sub(
                r"\.(?:svg|png|jpe?g|gif|webp|pdf|html?|json|xml|ttl|rdf|nt|nq)$",
                "",
                doi,
                flags=re.IGNORECASE,
            )
            if doi:
                found.add(doi)
    return sorted(found)


def extract_arxiv_ids(*values: Any) -> list[str]:
    """Extract arXiv identifiers only from explicit arXiv labels, URLs, or DOI forms.

    A naked YYYY.NNNNN substring is not sufficient: bibliographic DOI suffixes
    frequently contain the same shape and must not be misclassified as arXiv IDs.
    """
    found: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        for pattern in (ARXIV_LABELLED_RE, ARXIV_URL_RE, ARXIV_DOI_RE):
            found.update(match.group(1).casefold() for match in pattern.finditer(value))
    return sorted(found)


def parse_date(value: Any) -> str | None:
    if isinstance(value, list):
        for item in value:
            parsed = parse_date(item)
            if parsed:
                return parsed
        return None
    if isinstance(value, dict):
        parts = value.get("date-parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], list):
            try:
                year, *rest = parts[0]
                month = rest[0] if len(rest) > 0 else 1
                day = rest[1] if len(rest) > 1 else 1
                return date(int(year), int(month), int(day)).isoformat()
            except (TypeError, ValueError):
                return None
        for key in ("date", "value", "@value"):
            if key in value:
                return parse_date(value[key])
        return None
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = value.strip()
    try:
        return datetime.fromisoformat(candidate.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        try:
            return date.fromisoformat(candidate[:10]).isoformat()
        except ValueError:
            try:
                return parsedate_to_datetime(candidate).date().isoformat()
            except (TypeError, ValueError, OverflowError):
                return None


def fetch_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 35,
) -> Any:
    request_headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        **(headers or {}),
    }
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise DiscoveryError(f"Response too large for {url}")
    except HTTPError as exc:
        retry_after = None
        try:
            raw_retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if raw_retry_after:
                retry_after = max(0.0, float(raw_retry_after))
        except (TypeError, ValueError):
            retry_after = None
        raise DiscoveryError(
            f"HTTP {exc.code} for {url}",
            status_code=exc.code,
            retry_after=retry_after,
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise DiscoveryError(f"Request failed for {url}: {exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DiscoveryError(f"Invalid JSON returned by {url}") from exc



class PrimaryPageHTMLParser(HTMLParser):
    """Extract metadata and visible text from an independently fetched source page."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "canvas", "iframe", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, list[str]] = {}
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.canonical_url = ""
        self.in_title = False
        self.skip_depth = 0
        self.links: list[dict[str, str]] = []
        self.active_anchor: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.casefold()
        values = {key.casefold(): value or "" for key, value in attrs}
        if self.skip_depth:
            self.skip_depth += 1
            return
        if tag in self.SKIP_TAGS:
            self.skip_depth = 1
            return
        if tag == "a" and values.get("href"):
            self.active_anchor = {"href": values["href"].strip(), "text": []}
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            key = (
                values.get("property") or values.get("name")
                or values.get("itemprop") or ""
            ).strip().casefold()
            value = values.get("content", "").strip()
            if key and value:
                self.meta.setdefault(key, []).append(value)
        elif tag == "link" and "canonical" in values.get("rel", "").casefold().split():
            self.canonical_url = values.get("href", "").strip()
        elif tag in {"p", "div", "article", "section", "li", "h1", "h2", "h3", "br"}:
            self.text_parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth:
            self.skip_depth -= 1
            return
        if tag.casefold() == "a" and self.active_anchor is not None:
            anchor_text = re.sub(r"\s+", " ", " ".join(self.active_anchor["text"])).strip()
            self.links.append({"href": self.active_anchor["href"], "anchor_text": anchor_text[:300]})
            self.active_anchor = None
        if tag.casefold() == "title":
            self.in_title = False
        if tag.casefold() in {"p", "div", "article", "section", "li", "h1", "h2", "h3"}:
            self.text_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        value = re.sub(r"\s+", " ", data).strip()
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        else:
            self.text_parts.append(value)
        if self.active_anchor is not None:
            self.active_anchor["text"].append(value)


SENSITIVE_URL_PARAMS = {
    "access_token", "refresh_token", "token", "api_key", "apikey",
    "authorization", "auth", "session", "sessionid", "sid",
    "password", "passwd", "secret", "signature", "sig",
}


def validate_public_http_url(value: str) -> list[str]:
    """Resolve and return only public IPs, rejecting credential-bearing URLs."""
    try:
        parsed = urlparse(value)
        if (
            parsed.scheme.casefold() not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise DiscoveryError("Unsupported source URL")
        if any(
            key.casefold() in SENSITIVE_URL_PARAMS
            for key, _ in parse_qsl(parsed.query, keep_blank_values=True)
        ):
            raise DiscoveryError("Source URL contains a sensitive query parameter")
        host = parsed.hostname.rstrip(".")
        port = parsed.port or (443 if parsed.scheme.casefold() == "https" else 80)
        try:
            addresses = {ipaddress.ip_address(host)}
        except ValueError:
            records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            addresses = {
                ipaddress.ip_address(record[4][0].split("%", 1)[0])
                for record in records
            }
        if not addresses or any(not address.is_global for address in addresses):
            raise DiscoveryError("Source URL does not resolve exclusively to public addresses")
        return sorted(address.compressed for address in addresses)
    except DiscoveryError:
        raise
    except (OSError, ValueError) as exc:
        raise DiscoveryError("Source URL could not be validated") from exc


class PinnedHTTPConnection(http.client.HTTPConnection):
    """Connect to the exact public IP validated before opening the HTTP request."""

    def __init__(self, host: str, connect_ip: str, port: int, timeout: int) -> None:
        super().__init__(host, port=port, timeout=timeout)
        self.connect_ip = connect_ip

    def connect(self) -> None:
        self.sock = socket.create_connection((self.connect_ip, self.port), self.timeout)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Pin TCP destination while retaining hostname validation and TLS SNI."""

    def __init__(self, host: str, connect_ip: str, port: int, timeout: int) -> None:
        super().__init__(
            host, port=port, timeout=timeout, context=ssl.create_default_context()
        )
        self.connect_ip = connect_ip

    def connect(self) -> None:
        raw_socket = socket.create_connection((self.connect_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(
                raw_socket, server_hostname=self.host
            )
        except Exception:
            raw_socket.close()
            raise


def _first_meta(parser: PrimaryPageHTMLParser, *keys: str) -> str:
    for key in keys:
        values = parser.meta.get(key.casefold(), [])
        for value in values:
            if value.strip():
                return value.strip()
    return ""


def _limited_words(value: str, limit: int = 20) -> str:
    return " ".join(value.split()[:limit])


def parse_primary_page_html(
    html: str, source_url: str, *, final_url: str | None = None
) -> dict[str, Any]:
    """Build a discovery observation solely from HTML fetched from the source URL."""
    parser = PrimaryPageHTMLParser()
    parser.feed(html)
    parser.close()

    title = _first_meta(
        parser, "og:title", "twitter:title", "citation_title"
    ) or " ".join(parser.title_parts).strip()
    description = _first_meta(
        parser, "og:description", "description", "twitter:description"
    )
    published = _first_meta(
        parser, "article:published_time", "datepublished", "date",
        "dc.date", "citation_publication_date", "datecreated"
    )
    authors: list[str] = []
    for key in (
        "citation_author", "author", "article:author", "dc.creator",
        "parsely-author",
    ):
        for value in parser.meta.get(key, []):
            for raw_author in re.split(r"[;|]", value):
                author = re.sub(r"\s+", " ", raw_author).strip()
                if author and author not in authors:
                    authors.append(author)

    body_text = re.sub(r"\s+", " ", " ".join(parser.text_parts)).strip()[:30000]
    content = " ".join(part for part in (description, body_text) if part).strip()
    if not title and not content:
        return {}

    resolved_url = normalise_url(final_url or source_url)
    source_host = (urlparse(resolved_url).hostname or "").casefold()
    canonical = normalise_url(parser.canonical_url)
    if canonical and (urlparse(canonical).hostname or "").casefold() == source_host:
        resolved_url = canonical

    return {
        "title": title,
        "url": resolved_url,
        "published_date": parse_date(published),
        "content": content,
        "public_description": _limited_words(description, 20),
        "authors": authors,
        "links": [
            {
                "url": urljoin(final_url or source_url, item["href"]),
                "anchor_text": item["anchor_text"],
            }
            for item in parser.links
            if item.get("href")
        ],
    }



def normalise_link_url(value: str) -> str:
    """Normalise an href while preserving a meaningful URI fragment."""
    if not isinstance(value, str) or not value.strip():
        return ""
    clean = normalise_url(value)
    if not clean:
        return ""
    fragment = urlparse(value.strip()).fragment
    return f"{clean}#{fragment}" if fragment else clean


def canonical_link_targets(
    works: dict[str, Any],
    distributions: dict[str, Any],
    application_mappings: dict[str, Any],
) -> set[str]:
    """Build exact target URLs from canonical DIO/ODI artefact metadata only."""
    targets: set[str] = set()
    url_fields = {
        "canonical_url", "canonical_hub", "repository", "homepage", "endpoint",
        "health_endpoint", "site_homepage", "namespace_document",
        "reference_vocabulary_uri", "canonical_namespace", "concept_url",
        "version_url", "pdf_url", "html_url", "frontend", "url",
    }

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in url_fields and isinstance(child, str):
                    target = normalise_link_url(child)
                    if target:
                        targets.add(target)
                elif isinstance(child, (dict, list)):
                    collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    collect(works)
    collect(distributions)
    collect(application_mappings)
    if isinstance(works.get("hub"), str):
        target = normalise_link_url(works["hub"])
        if target:
            targets.add(target)

    for work in works.get("works", []):
        if not isinstance(work, dict):
            continue
        for doi in work_doi_identifiers(work):
            targets.add(normalise_link_url(f"https://doi.org/{doi}"))
        arxiv = work.get("arxiv")
        if isinstance(arxiv, dict) and isinstance(arxiv.get("id"), str):
            arxiv_id = arxiv["id"].strip()
            if ARXIV_ID_RE.fullmatch(arxiv_id):
                targets.add(normalise_link_url(f"https://arxiv.org/abs/{arxiv_id}"))
                targets.add(normalise_link_url(f"https://doi.org/10.48550/arXiv.{arxiv_id}"))

    for group in distributions.get("works", []):
        if not isinstance(group, dict):
            continue
        for representation in group.get("representations", []):
            if not isinstance(representation, dict):
                continue
            identifier = representation.get("identifier")
            kind = representation.get("identifier_type")
            if not isinstance(identifier, str):
                continue
            if kind == "url":
                target = normalise_link_url(identifier)
                if target:
                    targets.add(target)
            elif kind == "doi":
                for doi in extract_dois(identifier):
                    targets.add(normalise_link_url(f"https://doi.org/{doi}"))

    mapping_doi_fields = {
        "archived_release_doi", "previous_archived_release_doi",
        "earlier_archived_release_doi", "first_archived_release_doi",
        "introduced_archived_release_doi", "base_mapping_first_archived_release_doi",
    }
    for mapping in application_mappings.get("mappings", []):
        if isinstance(mapping, dict):
            for field in mapping_doi_fields:
                for doi in extract_dois(mapping.get(field)):
                    targets.add(normalise_link_url(f"https://doi.org/{doi}"))
    return {target for target in targets if target}


def verify_page_links(
    page: dict[str, Any],
    source_url: str,
    targets: set[str],
    *,
    provider: str,
    verified_at: str,
) -> list[dict[str, str]]:
    """Return only exact hyperlinks from a fetched external page to canonical targets."""
    if is_first_party_url(source_url):
        return []
    matches = []
    for link in page.get("links", []):
        if not isinstance(link, dict):
            continue
        target = normalise_link_url(link.get("url", ""))
        if target not in targets:
            continue
        matches.append({
            "source_url": normalise_link_url(source_url),
            "target_url": target,
            "anchor_text": re.sub(r"\s+", " ", str(link.get("anchor_text") or "")).strip()[:300],
            "provider": provider,
            "verification": "html-href-exact-match",
            "verified_at": verified_at,
        })
    return matches


def fetch_primary_page(source_url: str, timeout: int = 8) -> dict[str, Any] | None:
    """Fetch a public HTML source directly, pinning every validated redirect target."""
    current_url = source_url
    try:
        for _ in range(6):
            addresses = validate_public_http_url(current_url)
            parsed = urlparse(current_url)
            scheme = parsed.scheme.casefold()
            host = parsed.hostname or ""
            port = parsed.port or (443 if scheme == "https" else 80)
            target = parsed.path or "/"
            if parsed.query:
                target += "?" + parsed.query
            connection_type = PinnedHTTPSConnection if scheme == "https" else PinnedHTTPConnection
            connection = connection_type(host, addresses[0], port, timeout)
            try:
                connection.request(
                    "GET",
                    target,
                    headers={
                        "Accept": "text/html,application/xhtml+xml;q=0.9",
                        "User-Agent": USER_AGENT,
                        "Accept-Encoding": "identity",
                        "Connection": "close",
                    },
                )
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    response.read(4096)
                    connection.close()
                    if not location:
                        return None
                    next_url = urljoin(current_url, location)
                    if scheme == "https" and urlparse(next_url).scheme.casefold() != "https":
                        return None
                    current_url = next_url
                    continue
                if response.status < 200 or response.status >= 300:
                    return None
                content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().casefold()
                if content_type not in {"text/html", "application/xhtml+xml"}:
                    return None
                content_length = response.getheader("Content-Length")
                if content_length and content_length.isdigit() and int(content_length) > 2_000_000:
                    return None
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    return None
                charset_match = re.search(
                    r"charset\s*=\s*['\"]?([^;'\"\s]+)",
                    response.getheader("Content-Type", ""),
                    re.IGNORECASE,
                )
                charset = charset_match.group(1) if charset_match else "utf-8"
            finally:
                connection.close()
            try:
                html = raw.decode(charset, errors="replace")
            except LookupError:
                html = raw.decode("utf-8", errors="replace")
            page = parse_primary_page_html(html, source_url, final_url=current_url)
            return page or None
    except (DiscoveryError, http.client.HTTPException, ssl.SSLError,
            URLError, TimeoutError, OSError, ValueError):
        return None
    return None


def is_first_party_url(value: str) -> bool:
    """Match the first-party apex domain and every subdomain, not lookalikes."""
    if not isinstance(value, str) or not value.strip():
        return False
    host = (urlparse(value.strip()).hostname or "").casefold().rstrip(".")
    domain = FIRST_PARTY_DOMAIN.casefold().rstrip(".")
    return host == domain or host.endswith(f".{domain}")


def brave_search_query(query: str) -> str:
    """Apply the first-party domain exclusion to every Brave query."""
    if not isinstance(query, str) or not query.strip():
        raise DiscoveryError("Brave search query must be a non-empty string")
    exclusion = f"NOT site:{FIRST_PARTY_DOMAIN}"
    if exclusion.casefold() in query.casefold():
        return query.strip()
    return f"{query.strip()} {exclusion}"


def search_brave_private(
    queries: list[dict[str, str]], api_key: str, max_results: int,
    mcp_max_results: int = 10,
) -> tuple[list[tuple[dict[str, Any], dict[str, str]]], dict[str, Any]]:
    """Use Brave result URLs transiently; never retain its title, snippet or ranking."""
    observations: list[tuple[dict[str, Any], dict[str, str]]] = []
    successful_requests = 0
    failed_requests = 0
    pages_not_retrieved = 0
    first_party_urls_excluded = 0
    primary_pages_fetched = 0
    url_only_candidates = 0

    for query in queries:
        query_limit = (
            mcp_max_results
            if query.get("group") == "mcp-directory-discovery"
            else max_results
        )
        result_limit = max(1, min(int(query_limit), 10))
        try:
            payload = fetch_json(
                BRAVE_SEARCH_ENDPOINT,
                method="POST",
                headers={"X-Subscription-Token": api_key},
                payload={
                    "q": brave_search_query(query["query"]),
                    "count": result_limit,
                    "country": "ALL",
                    "spellcheck": False,
                    "operators": True,
                    "result_filter": "web",
                },
                timeout=15,
            )
            web_payload = payload.get("web") if isinstance(payload, dict) else None
            if not isinstance(web_payload, dict):
                raise DiscoveryError("Invalid Brave response")
            results = web_payload.get("results", [])
            if not isinstance(results, list):
                raise DiscoveryError("Invalid Brave response")
            successful_requests += 1
        except DiscoveryError:
            failed_requests += 1
            continue

        for result in results[:result_limit]:
            if not isinstance(result, dict):
                continue
            locator = result.get("url")
            if not isinstance(locator, str) or not locator:
                continue
            if is_first_party_url(locator):
                first_party_urls_excluded += 1
                continue
            page = fetch_primary_page(locator)
            query_group = query.get("group", "private-discovery")
            safe_group = (
                query_group
                if query_group in {"mcp-directory-discovery", "reference-url-discovery"}
                else "private-discovery"
            )
            if page:
                primary_pages_fetched += 1
                observations.append((
                    page,
                    {"id": "", "query": "", "group": safe_group},
                ))
            else:
                pages_not_retrieved += 1
                # A page-fetch failure must not erase a URL returned for a
                # targeted DIO/ODI reference query. Retain only the URL, and only
                # after the same public-IP / credential safety checks.
                if safe_group in {"mcp-directory-discovery", "reference-url-discovery"}:
                    try:
                        validate_public_http_url(locator)
                    except DiscoveryError:
                        pass
                    else:
                        observations.append(({
                            "title": "External DIO/ODI reference URL — source page unavailable",
                            "url": normalise_url(locator),
                            "content": "",
                            "public_description": (
                                "URL-only lead; the original source page could not "
                                "be retrieved automatically and requires manual review."
                            ),
                        }, {"id": "", "query": "", "group": safe_group}))
                        url_only_candidates += 1
            time.sleep(0.1)
        time.sleep(0.2)

    errors = ["One or more Brave Search requests failed"] if failed_requests else []
    return observations, {
        "provider": "Brave Search (private discovery)",
        "enabled": True,
        "queries_attempted": len(queries),
        "requests_succeeded": successful_requests,
        "primary_pages_fetched": primary_pages_fetched,
        "primary_pages_not_retrieved": pages_not_retrieved,
        "url_only_candidates": url_only_candidates,
        "page_fetch_complete": pages_not_retrieved == 0,
        "first_party_urls_excluded": first_party_urls_excluded,
        "errors": errors,
        "complete": failed_requests == 0,
    }


def build_brave_only_queries(
    profile: dict[str, Any], shared_queries: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Return explicitly configured queries that are sent to Brave only."""
    configured = profile.get("brave_only_queries", [])
    if not isinstance(configured, list):
        raise DiscoveryError("brave_only_queries must be an array")

    seen = {
        re.sub(r"\s+", " ", item.get("query", "")).strip().casefold()
        for item in shared_queries if isinstance(item, dict)
    }
    queries: list[dict[str, str]] = []
    for item in configured:
        if not isinstance(item, dict):
            raise DiscoveryError("Each Brave-only query must be an object")
        query_id = item.get("id")
        query = item.get("query")
        if not isinstance(query_id, str) or not query_id.strip():
            raise DiscoveryError("Each Brave-only query needs a non-empty id")
        if not isinstance(query, str) or not query.strip():
            raise DiscoveryError("Each Brave-only query needs a non-empty query")
        key = re.sub(r"\s+", " ", query).strip().casefold()
        if key in seen:
            continue
        seen.add(key)
        queries.append({"id": query_id.strip(), "query": query.strip(), "group": "brave-only"})
    return queries


def read_json(path: str) -> dict[str, Any]:
    try:
        value = json.loads((ROOT / path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DiscoveryError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise DiscoveryError(f"{path} must contain a JSON object")
    return value


def work_doi_identifiers(work: dict[str, Any]) -> list[str]:
    """Return only DOI values that identify this work or one of its versions."""
    values: list[str] = []
    for field in (
        "version_doi", "concept_doi", "current_version_doi",
        "reference_model_concept_doi", "preferred_relation_identifier",
    ):
        values.extend(extract_dois(work.get(field)))
    for collection_name in ("versions", "releases"):
        collection = work.get(collection_name, [])
        if isinstance(collection, list):
            for item in collection:
                if isinstance(item, dict):
                    values.extend(extract_dois(item.get("doi")))
    current_release = work.get("current_release")
    if isinstance(current_release, dict):
        values.extend(extract_dois(current_release.get("doi")))
    return list(dict.fromkeys(values))


def build_search_queries(
    profile: dict[str, Any], works: dict[str, Any]
) -> list[dict[str, str]]:
    queries: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(query_id: str, query: str, group: str) -> None:
        # Keep punctuation and quotation marks: DIO/ODI and dio-odi are
        # deliberately distinct query forms, and quotes change search semantics.
        key = re.sub(r"\s+", " ", query).strip().casefold()
        if key and key not in seen:
            seen.add(key)
            queries.append({"id": query_id, "query": query, "group": group})

    configured_identity_queries = profile.get("identity_queries")
    if configured_identity_queries is None:
        # Backwards compatibility for older profiles without explicit query syntax.
        for index, phrase in enumerate(profile.get("identity_phrases", []), start=1):
            if isinstance(phrase, str) and phrase.strip():
                add(f"identity-{index}", f'"{phrase.strip()}"', "identity")
    else:
        if not isinstance(configured_identity_queries, list):
            raise DiscoveryError("identity_queries must be an array")
        for item in configured_identity_queries:
            if not isinstance(item, dict):
                raise DiscoveryError("Each identity query must be an object")
            query_id = item.get("id")
            query = item.get("query")
            if not isinstance(query_id, str) or not query_id.strip():
                raise DiscoveryError("Each identity query needs a non-empty id")
            if not isinstance(query, str) or not query.strip():
                raise DiscoveryError("Each identity query needs a non-empty query")
            add(query_id.strip(), query.strip(), "identity")

    author = works.get("author", {})
    orcid = author.get("orcid") if isinstance(author, dict) else None
    if isinstance(orcid, str) and orcid.strip():
        add("author-orcid", f'"{orcid.strip()}"', "author-identifier")

    for index, anchor in enumerate(profile.get("concept_anchors", []), start=1):
        if isinstance(anchor, str) and anchor.strip():
            add(f"concept-{index}", f'"{anchor.strip()}"', "concept-anchor")

    limit = profile.get("work_title_query_limit", 8)
    if not isinstance(limit, int) or limit < 0:
        raise DiscoveryError("work_title_query_limit must be a non-negative integer")
    eligible = [
        work for work in works.get("works", [])
        if isinstance(work, dict)
        and isinstance(work.get("title"), str)
        and work.get("type") in {
            "dataset", "publication-preprint", "publication-article",
            "web-publication", "research-report",
        }
    ]
    excluded_titles_value = profile.get("excluded_work_titles", [])
    if not isinstance(excluded_titles_value, list):
        raise DiscoveryError("excluded_work_titles must be an array")
    excluded_titles = {
        normalise_text(title)
        for title in excluded_titles_value
        if isinstance(title, str) and title.strip()
    }

    # Existing registry order is canonical; exclusions do not pull in later titles.
    title_query_index = 0
    for work in eligible[:limit]:
        title = work["title"].strip()
        if normalise_text(title) in excluded_titles:
            continue
        title_query_index += 1
        add(
            f"work-title-{title_query_index}",
            f'"{title}"',
            "known-work-title",
        )

    relationship_queries = profile.get("relationship_queries", [])
    if not isinstance(relationship_queries, list):
        raise DiscoveryError("relationship_queries must be an array")
    for item in relationship_queries:
        if not isinstance(item, dict):
            raise DiscoveryError("Each relationship query must be an object")
        query_id = item.get("id")
        query = item.get("query")
        if not isinstance(query_id, str) or not query_id.strip():
            raise DiscoveryError("Each relationship query needs a non-empty id")
        if not isinstance(query, str) or not query.strip():
            raise DiscoveryError("Each relationship query needs a non-empty query")
        add(query_id.strip(), query.strip(), "external-relationship")

    # Query exact canonical artifact URLs as well as names and identifiers. This
    # captures catalogue records that link to a DIO/ODI artifact without repeating
    # its title or describing DIO/ODI in their page text.
    reference_url_limit = profile.get("reference_url_query_limit", 25)
    if not isinstance(reference_url_limit, int) or reference_url_limit < 0:
        raise DiscoveryError("reference_url_query_limit must be a non-negative integer")
    reference_urls: list[str] = []
    url_fields = (
        "canonical_url", "canonical_hub", "repository", "homepage",
        "endpoint", "health_endpoint", "site_homepage", "namespace_document",
        "reference_vocabulary_uri", "canonical_namespace",
    )
    for work in works.get("works", []):
        if not isinstance(work, dict):
            continue
        for field in url_fields:
            value = work.get(field)
            if isinstance(value, str) and value.startswith(("http://", "https://")):
                parsed = urlparse(value)
                if (parsed.hostname or "").casefold() not in {"doi.org", "dx.doi.org"}:
                    clean = normalise_url(value)
                    if clean and clean not in reference_urls:
                        reference_urls.append(clean)
        arxiv = work.get("arxiv")
        if isinstance(arxiv, dict):
            for field in ("concept_url", "version_url"):
                value = arxiv.get(field)
                if isinstance(value, str) and value.startswith("https://"):
                    clean = normalise_url(value)
                    if clean and clean not in reference_urls:
                        reference_urls.append(clean)
        representations = work.get("web_representations", [])
        if isinstance(representations, list):
            for representation in representations:
                if isinstance(representation, dict):
                    value = representation.get("url")
                    if isinstance(value, str) and value.startswith("https://"):
                        clean = normalise_url(value)
                        if clean and clean not in reference_urls:
                            reference_urls.append(clean)
    for index, value in enumerate(reference_urls[:reference_url_limit], start=1):
        add(f"reference-url-{index}", f'"{value}"', "reference-url-discovery")

    mcp_directory_queries = profile.get("mcp_directory_queries", [])
    if not isinstance(mcp_directory_queries, list):
        raise DiscoveryError("mcp_directory_queries must be an array")
    for item in mcp_directory_queries:
        if not isinstance(item, dict):
            raise DiscoveryError("Each MCP directory query must be an object")
        query_id = item.get("id")
        query = item.get("query")
        if not isinstance(query_id, str) or not query_id.strip():
            raise DiscoveryError("Each MCP directory query needs a non-empty id")
        if not isinstance(query, str) or not query.strip():
            raise DiscoveryError("Each MCP directory query needs a non-empty query")
        add(query_id.strip(), query.strip(), "mcp-directory-discovery")

    # Search for references to canonical research identifiers as well as titles.
    # Only the work's own DOI fields and version records are used here; cited DOIs
    # embedded in notes or abstracts are deliberately not treated as its identity.
    identifier_limit = profile.get("identifier_query_limit", 6)
    if not isinstance(identifier_limit, int) or identifier_limit < 0:
        raise DiscoveryError("identifier_query_limit must be a non-negative integer")
    identifier_count = 0
    arxiv_count = 0
    for work in works.get("works", []):
        if not isinstance(work, dict):
            continue
        own_dois = work_doi_identifiers(work)
        for doi in own_dois:
            if identifier_count >= identifier_limit:
                break
            identifier_count += 1
            add(f"work-doi-{identifier_count}", f'"{doi}"', "work-identifier")

        arxiv = work.get("arxiv")
        if isinstance(arxiv, dict) and isinstance(arxiv.get("id"), str):
            arxiv_id = arxiv["id"].strip()
            if ARXIV_ID_RE.fullmatch(arxiv_id):
                arxiv_count += 1
                add(
                    f"work-arxiv-{arxiv_count}",
                    f'"arXiv:{arxiv_id}"',
                    "work-identifier",
                )
                # Search for the canonical URL as quoted text and as an explicit
                # in-text reference. These target third-party mirrors, summaries,
                # citations, and automated arXiv-processing pages across the web.
                add(
                    f"work-arxiv-abs-url-{arxiv_count}",
                    f'"https://arxiv.org/abs/{arxiv_id}"',
                    "work-identifier",
                )
                add(
                    f"work-arxiv-abs-domain-{arxiv_count}",
                    f'"arxiv.org/abs/{arxiv_id}"',
                    "work-identifier",
                )
                add(
                    f"work-arxiv-intext-{arxiv_count}",
                    f'intext:"arxiv.org/abs/{arxiv_id}"',
                    "work-identifier",
                )
                add(
                    f"work-arxiv-inurl-{arxiv_count}",
                    f"inurl:{arxiv_id}",
                    "work-identifier",
                )

    return queries


def existing_evidence_index(feed: dict[str, Any]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for event in feed.get("events", []):
        if not isinstance(event, dict) or not isinstance(event.get("id"), str):
            continue
        evidence = event.get("evidence", {})
        sources = evidence.get("sources", []) if isinstance(evidence, dict) else []
        if not isinstance(sources, list):
            continue
        for source in sources:
            if not isinstance(source, dict):
                continue
            url = normalise_url(source.get("url", ""))
            if url:
                index.setdefault(url, []).append(event["id"])
    return index


def build_known_context(
    works: dict[str, Any],
    distributions: dict[str, Any],
    external_reception: dict[str, Any],
    application_mappings: dict[str, Any],
    feed: dict[str, Any],
    research_genealogy: dict[str, Any] | None = None,
    provider_queries: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    title_to_work: dict[str, str] = {}
    work_id_to_title: dict[str, str] = {}
    doi_to_work: dict[str, str] = {}
    arxiv_to_work: dict[str, str] = {}
    known_urls: set[str] = set()
    known_ids: set[str] = set()
    author = works.get("author", {}) if isinstance(works.get("author"), dict) else {}
    author_name = str(author.get("name") or "")
    author_orcid = str(author.get("orcid") or "")
    author_handles: set[str] = set()
    own_domains: set[str] = set()
    owned_url_prefixes: set[str] = set()
    research_artifact_urls: set[str] = set()
    author_research_artifact_urls: set[str] = set()

    if author_name:
        folded_author_name = ascii_fold(author_name).casefold()
        slug = re.sub(r"[^a-z0-9]+", "-", folded_author_name).strip("-")
        compact = re.sub(r"[^a-z0-9]", "", folded_author_name)
        if slug:
            author_handles.add(slug)
        if compact:
            author_handles.add(compact)

    def add_urls_from_fields(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {
                    "url", "canonical_url", "canonical_hub", "repository", "endpoint",
                    "health_endpoint", "concept_url", "version_url", "pdf_url", "html_url",
                    "site_homepage", "namespace_document", "frontend",
                } and isinstance(child, str):
                    normalised = normalise_url(child)
                    if normalised:
                        known_urls.add(normalised)
                elif isinstance(child, (dict, list)):
                    add_urls_from_fields(child)
        elif isinstance(value, list):
            for child in value:
                add_urls_from_fields(child)

    def remember_owned_url(value: Any, *, account_prefix: bool = False) -> None:
        if not isinstance(value, str):
            return
        normalised = normalise_url(value)
        if not normalised:
            return
        owned_url_prefixes.add(normalised)
        parsed = urlparse(normalised)
        host = (parsed.hostname or "").casefold()
        segments = [part for part in parsed.path.split("/") if part]
        if account_prefix and host == "github.com" and segments:
            author_handles.add(segments[0].casefold())
            owned_url_prefixes.add(f"https://github.com/{segments[0].casefold()}")
        elif account_prefix and host == "dev.to" and segments:
            author_handles.add(segments[0].casefold())
            owned_url_prefixes.add(f"https://dev.to/{segments[0].casefold()}")
        elif account_prefix and host.endswith("medium.com"):
            owned_url_prefixes.add(f"https://{host}")
        elif account_prefix and host.endswith("hashnode.dev"):
            owned_url_prefixes.add(f"https://{host}")

    person_uri = author.get("person_uri")
    if isinstance(person_uri, str):
        person_host = (urlparse(person_uri).hostname or "").casefold()
        if person_host:
            own_domains.add(person_host)

    for work in works.get("works", []):
        if not isinstance(work, dict):
            continue
        work_id = work.get("id")
        title = work.get("title")
        if isinstance(work_id, str) and isinstance(title, str):
            title_to_work[normalise_text(title)] = work_id
            work_id_to_title[work_id] = title
        for doi in work_doi_identifiers(work):
            known_ids.add(doi)
            if isinstance(work_id, str):
                doi_to_work[doi] = work_id
        arxiv = work.get("arxiv")
        if isinstance(arxiv, dict):
            arxiv_id = arxiv.get("id")
            if isinstance(arxiv_id, str):
                normalised_arxiv = arxiv_id.casefold()
                known_ids.add(normalised_arxiv)
                if isinstance(work_id, str):
                    arxiv_to_work[normalised_arxiv] = work_id
        add_urls_from_fields(work)
        for field in ("canonical_url", "repository", "site_homepage", "frontend"):
            remember_owned_url(work.get(field), account_prefix=True)

    for work in works.get("works", []):
        if isinstance(work, dict):
            for field in ("canonical_url", "site_homepage"):
                value = work.get(field)
                if isinstance(value, str):
                    host = (urlparse(value).hostname or "").casefold()
                    if host and host.endswith("danielberanek.cz"):
                        own_domains.add("danielberanek.cz")

    # A distribution's explicit identifier belongs to the work named by its registry group.
    for work_group in distributions.get("works", []):
        if not isinstance(work_group, dict):
            continue
        work_id = work_group.get("work")
        for representation in work_group.get("representations", []):
            if not isinstance(representation, dict):
                continue
            identifier = representation.get("identifier")
            identifier_type = representation.get("identifier_type")
            if identifier_type == "doi":
                for doi in extract_dois(identifier):
                    known_ids.add(doi)
                    if isinstance(work_id, str):
                        doi_to_work[doi] = work_id
            elif identifier_type == "url":
                normalised = normalise_url(identifier)
                if normalised:
                    known_urls.add(normalised)
                remember_owned_url(identifier, account_prefix=True)
            add_urls_from_fields(representation)

    # External Reception URLs identify reception records. cited_sources URLs are
    # bibliographic edges, not alternate identities for the reception record.
    for field in ("target_works", "entries"):
        for record in external_reception.get(field, []):
            if not isinstance(record, dict):
                continue
            record_url = record.get("url")
            normalised = normalise_url(record_url)
            if normalised:
                known_urls.add(normalised)
                parsed = urlparse(normalised)
                if parsed.hostname in {"doi.org", "dx.doi.org"}:
                    known_ids.update(extract_dois(parsed.path))
            for alias in record.get("discovery_url_aliases", []):
                if isinstance(alias, dict):
                    alias_url = normalise_url(alias.get("url", ""))
                    if alias_url:
                        known_urls.add(alias_url)
            if field == "target_works":
                homepage = normalise_url(record.get("homepage", ""))
                if homepage:
                    known_urls.add(homepage)

    application_doi_fields = {
        "archived_release_doi", "previous_archived_release_doi",
        "earlier_archived_release_doi", "first_archived_release_doi",
        "introduced_archived_release_doi", "base_mapping_first_archived_release_doi",
    }
    for mapping in application_mappings.get("mappings", []):
        if not isinstance(mapping, dict):
            continue
        for field in application_doi_fields:
            known_ids.update(extract_dois(mapping.get(field)))
        add_urls_from_fields(mapping)

    if isinstance(works.get("hub"), str):
        hub = normalise_url(works["hub"])
        if hub:
            known_urls.add(hub)
            host = (urlparse(hub).hostname or "").casefold()
            if host.endswith("danielberanek.cz"):
                own_domains.add("danielberanek.cz")
            remember_owned_url(hub)

    for identifier in known_ids:
        match = re.fullmatch(r"10\.5281/zenodo\.(\d+)", identifier)
        if match:
            alias = normalise_url(f"https://zenodo.org/records/{match.group(1)}")
            if alias:
                known_urls.add(alias)

    genealogy = research_genealogy if isinstance(research_genealogy, dict) else {}
    confirmed_collection_ids: set[str] = set()
    expected_person_uri = author.get("person_uri")
    for collection in genealogy.get("source_collections", []):
        if not isinstance(collection, dict):
            continue
        profile_url = normalise_url(collection.get("url", ""))
        if profile_url:
            known_urls.add(profile_url)
        attribution = collection.get("attribution", {})
        if (
            isinstance(attribution, dict)
            and attribution.get("status") == "author-confirmed"
            and expected_person_uri
            and attribution.get("person_uri") == expected_person_uri
            and isinstance(collection.get("id"), str)
        ):
            confirmed_collection_ids.add(collection["id"])

    for artefact in genealogy.get("artefacts", []):
        if not isinstance(artefact, dict):
            continue
        artefact_url = normalise_url(artefact.get("url", ""))
        if not artefact_url:
            continue
        known_urls.add(artefact_url)
        research_artifact_urls.add(artefact_url)
        uploader = normalise_text(artefact.get("uploader_attribution", ""))
        if (
            artefact.get("source_collection_id") in confirmed_collection_ids
            and uploader
            and uploader == normalise_text(author_name)
        ):
            author_research_artifact_urls.add(artefact_url)

    evidence_index = existing_evidence_index(feed)
    known_urls.update(evidence_index)
    return {
        "title_to_work": title_to_work,
        "work_id_to_title": work_id_to_title,
        "doi_to_work": doi_to_work,
        "arxiv_to_work": arxiv_to_work,
        "known_urls": known_urls,
        "known_ids": known_ids,
        "evidence_index": evidence_index,
        "author_name": author_name,
        "author_orcid": author_orcid,
        "author_handles": author_handles,
        "own_domains": own_domains,
        "owned_url_prefixes": owned_url_prefixes,
        "research_artifact_urls": research_artifact_urls,
        "author_research_artifact_urls": author_research_artifact_urls,
    }


def detect_source_ownership(url: str, context: dict[str, Any]) -> dict[str, str] | None:
    """Return a cautious ownership/profile signal derived from canonical author metadata."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    path = (parsed.path or "").casefold()
    normalised = normalise_url(url)
    if normalised and normalised in context.get("author_research_artifact_urls", set()):
        return {
            "subclass": "author-curated-research-artefact",
            "confidence": "high",
            "basis": "The exact item URL is recorded in the Research Genealogy Registry under an author-confirmed platform collection and matching uploader attribution.",
        }
    orcid = str(context.get("author_orcid") or "").casefold()
    if orcid and orcid in normalised.casefold():
        return {
            "subclass": "author-profile",
            "confidence": "high",
            "basis": "The URL identifies the canonical author ORCID profile.",
        }

    for domain in context.get("own_domains", set()):
        if host == domain or host.endswith("." + domain):
            return {
                "subclass": "author-maintained-web-presence",
                "confidence": "high",
                "basis": "The URL is on a first-party domain derived from the canonical author URI.",
            }

    if host.endswith(".github.io"):
        pages_owner = host.removesuffix(".github.io")
        if pages_owner in context.get("author_handles", set()):
            return {
                "subclass": "author-maintained-web-presence",
                "confidence": "high",
                "basis": "The GitHub Pages hostname matches the author account derived from canonical repository metadata.",
            }

    for prefix in context.get("owned_url_prefixes", set()):
        if normalised == prefix or normalised.startswith(prefix.rstrip("/") + "/"):
            if host == "github.com":
                return {
                    "subclass": "author-profile-or-repository",
                    "confidence": "high",
                    "basis": "The GitHub account or repository path matches an owner handle derived from canonical repository metadata.",
                }
            return {
                "subclass": "author-controlled-distribution",
                "confidence": "high",
                "basis": "The URL matches an author-confirmed canonical distribution or repository location.",
            }

    segments = [part for part in path.split("/") if part]
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_fold(path).casefold()).strip("-")
    handles = context.get("author_handles", set())
    matching_handle = next(
        (handle for handle in sorted(handles, key=len, reverse=True)
         if handle and (handle in slug or handle in segments)),
        None,
    )
    if not matching_handle:
        return None

    if host == "github.com":
        return {
            "subclass": "author-profile-or-repository",
            "confidence": "high",
            "basis": "The GitHub account path matches an owner handle derived from canonical repository metadata.",
        }
    if host == "researchgate.net" and "profile" in segments:
        return {
            "subclass": "author-profile",
            "confidence": "high",
            "basis": "The ResearchGate profile path matches the canonical author name.",
        }
    if host == "huggingface.co" and len(segments) >= 2 and segments[1] in handles:
        return {
            "subclass": "author-associated-distribution",
            "confidence": "medium",
            "basis": "The Hugging Face owner slug matches the canonical author name and the page refers to a canonical DIO/ODI work.",
        }
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        return {
            "subclass": "author-associated-social-content",
            "confidence": "medium",
            "basis": "The LinkedIn URL slug contains the canonical author name; post ownership should still be confirmed on the platform.",
        }
    if host == "bioregistry.io" and "contributor" in segments:
        return {
            "subclass": "author-profile",
            "confidence": "high",
            "basis": "The Bioregistry contributor URL is tied to the canonical author identity.",
        }
    if host == "huggingface.co":
        return {
            "subclass": "author-associated-platform-content",
            "confidence": "medium",
            "basis": "The platform URL contains an account slug matching the canonical author name.",
        }
    return {
        "subclass": "author-associated-platform-content",
        "confidence": "low",
        "basis": "The URL contains a slug matching the canonical author name; control of the account is not established.",
    }


def looks_like_external_registry_or_application(candidate: dict[str, Any]) -> tuple[str, str] | None:
    parsed = urlparse(candidate.get("source_url", ""))
    host = (parsed.hostname or "").casefold()
    segments = [part.casefold() for part in (parsed.path or "").split("/") if part]
    title_snippet = normalise_text(
        str(candidate.get("title") or "") + " " + str(candidate.get("snippet") or "")
    )
    if any(part in {"contributor", "profile", "profiles", "authors", "people", "users"} for part in segments):
        return None
    if host in {
        "zenodo.org", "figshare.com", "papers.ssrn.com", "ssrn.com",
        "arxiv.org", "github.com", "huggingface.co",
    }:
        return None
    if any(part in {"registry", "prefix", "entry", "entries", "terminology"} for part in segments):
        return ("registry-record-lead", "A third-party registry-like record URL was found; verify the actual record and its authority.")
    if any(phrase in title_snippet for phrase in (
        "registered in", "registry record", "registered as a", "prefix registration",
        "terminology record", "vocabulary entry", "controlled vocabulary",
        "reference vocabulary", "concept scheme", "prefix record",
    )):
        return ("registry-or-vocabulary-lead", "The page text suggests an external registry or vocabulary relationship; verify the underlying record.")
    if any(phrase in title_snippet for phrase in (
        "implemented in", "implementation of", "integrates with", "integration with",
        "deployed in", "adopted by", "used by", "application of dio",
    )):
        return ("application-or-implementation-lead", "The page text suggests an external application or implementation; verify that it is independent and substantive.")
    return None


def resolve_result(
    result: dict[str, Any],
    *,
    provider: str,
    query: dict[str, str],
    context: dict[str, Any],
    identity_phrases: list[str],
    concept_anchors: list[str],
) -> dict[str, Any] | None:
    title = str(result.get("title") or "").strip()
    location = result.get("primary_location") or {}
    url = str(result.get("url") or location.get("landing_page_url") or "").strip()
    if not url:
        doi_value = result.get("doi")
        if isinstance(doi_value, str) and doi_value:
            url = doi_value if doi_value.startswith("http") else f"https://doi.org/{doi_value}"
    clean_url = normalise_url(url)
    if not clean_url:
        return None

    content = str(
        result.get("content") or result.get("description") or result.get("abstract") or ""
    ).strip()
    combined = " ".join((title, content, url, str(result.get("doi") or "")))
    folded = normalise_text(combined)

    # A provider DOI or an identifier encoded in the landing URL identifies
    # the result itself. DOI strings merely mentioned in text remain references.
    primary_dois = set(extract_dois(result.get("doi")))
    url_dois, url_arxiv_ids = identifiers_from_url(clean_url)
    primary_dois.update(url_dois)
    structured_arxiv_id = str(result.get("arxiv_id") or "").strip()
    structured_arxiv_match = ARXIV_ID_RE.fullmatch(structured_arxiv_id)
    primary_arxiv_ids = (
        {structured_arxiv_match.group(1).casefold()}
        if structured_arxiv_match else set()
    )
    primary_arxiv_ids.update(url_arxiv_ids)
    primary_arxiv_ids.update(extract_arxiv_ids(result.get("doi")))
    referenced_dois = set(extract_dois(title, content))
    referenced_dois.difference_update(primary_dois)
    referenced_arxiv_ids = set(extract_arxiv_ids(title, content))
    referenced_arxiv_ids.difference_update(primary_arxiv_ids)

    work_ids: set[str] = set()
    for doi in primary_dois | referenced_dois:
        work_id = context["doi_to_work"].get(doi)
        if work_id:
            work_ids.add(work_id)
    for arxiv_id in primary_arxiv_ids | referenced_arxiv_ids:
        work_id = context["arxiv_to_work"].get(arxiv_id)
        if work_id:
            work_ids.add(work_id)

    matched_signals: list[str] = []
    matched_identity_phrases = [
        phrase for phrase in identity_phrases
        if normalise_text(phrase) and normalise_text(phrase) in folded
    ]
    if matched_identity_phrases:
        matched_signals.append("core-identity-phrase")
    if query.get("group") == "mcp-directory-discovery":
        matched_signals.append("mcp-directory-query")
    elif query.get("group") == "reference-url-discovery":
        matched_signals.append("canonical-reference-url-query")
    if any(
        normalise_text(phrase) != normalise_text("Digital Identity Optimization")
        for phrase in matched_identity_phrases
    ):
        matched_signals.append("distinctive-identity-phrase")
    concept_anchor_matched = any(
        normalise_text(anchor) in folded for anchor in concept_anchors
    )

    matched_work_id, title_similarity = resolve_work_title(title, context["title_to_work"])
    if matched_work_id:
        work_ids.add(matched_work_id)
        matched_signals.append(
            "exact-known-work-title" if title_similarity == 1.0 else "similar-known-work-title"
        )

    if any(doi in context["known_ids"] for doi in primary_dois):
        matched_signals.append("known-doi")
    if any(doi in context["doi_to_work"] for doi in referenced_dois):
        matched_signals.append("known-doi-reference")
    if any(arxiv_id in context["arxiv_to_work"] for arxiv_id in referenced_arxiv_ids):
        matched_signals.append("known-arxiv-reference")
    if any(arxiv_id in context["arxiv_to_work"] for arxiv_id in primary_arxiv_ids):
        matched_signals.append("known-arxiv-identifier")
    if any(orcid in combined for orcid in context.get("orcid_values", [])):
        matched_signals.append("author-orcid")
    if any(
        normalise_text(author_name) in folded
        for author_name in context.get("author_names") or [context.get("author_name", "")]
        if normalise_text(author_name)
    ):
        matched_signals.append("author-name")

    concept_identity_context = {
        "core-identity-phrase",
        "author-orcid",
        "known-doi",
        "known-doi-reference",
        "known-arxiv-reference",
        "known-arxiv-identifier",
        "exact-known-work-title",
        "similar-known-work-title",
    }
    if concept_anchor_matched and concept_identity_context.intersection(matched_signals):
        matched_signals.append("distinctive-concept-anchor")

    # Concept-anchor queries are deliberately gated: a generic topical mention
    # cannot enter the review queue unless it is also connected to canonical
    # DIO/ODI identity, a known work/identifier, or the author's ORCID.
    if (
        query.get("group") in {"concept-anchor", "private-discovery"}
        and concept_anchor_matched
        and "distinctive-concept-anchor" not in matched_signals
    ):
        return None

    if (
        "core-identity-phrase" in matched_signals
        and ("author-orcid" in matched_signals or "author-name" in matched_signals)
    ):
        matched_signals.append("author-linked-identity")
    if (
        "distinctive-concept-anchor" in matched_signals
        and ("core-identity-phrase" in matched_signals or "author-orcid" in matched_signals)
    ):
        matched_signals.append("identity-linked-concept")

    authorship_status = "not-provided"
    detected_authors = result.get("authors", [])
    if isinstance(detected_authors, str):
        detected_authors = [detected_authors]
    if not isinstance(detected_authors, list):
        detected_authors = []
    detected_authors = [
        str(author).strip() for author in detected_authors
        if isinstance(author, str) and author.strip()
    ]

    if provider in {"OpenAlex", "Crossref"} and re.match(r"^authors\s*:", content, re.IGNORECASE):
        authors_text = content.split(":", 1)[1]
        canonical_authors = context.get("author_names") or [context.get("author_name", "")]
        author_names = [
            normalise_text(name) for name in canonical_authors
            if isinstance(name, str) and normalise_text(name)
        ]
        authors_normalized = normalise_text(authors_text)
        if any(name in authors_normalized for name in author_names):
            authorship_status = "author-listed"
        elif authors_text.strip():
            authorship_status = "other-authors-listed"
    elif provider == "Primary source page" and detected_authors:
        canonical_authors = context.get("author_names") or [context.get("author_name", "")]
        author_names = [
            normalise_text(name) for name in canonical_authors
            if isinstance(name, str) and normalise_text(name)
        ]
        normalized_metadata_authors = [
            normalise_text(author) for author in detected_authors
        ]
        author_is_listed = any(
            re.search(rf"(?<!\w){re.escape(name)}(?!\w)", author)
            for name in author_names
            for author in normalized_metadata_authors
            if name
        )
        authorship_status = (
            "author-listed" if author_is_listed else "other-authors-listed"
        )

    # Discovery is intentionally high-recall. Signals and scores describe the
    # strength of a possible DIO/ODI relation; they never decide whether a result
    # enters the human review queue. In particular, a result returned for an
    # explicit URL/identifier query must survive even when its page metadata has
    # no canonical phrase, author name, DOI, or arXiv marker.
    if (
        "known-doi" in matched_signals
        or "exact-known-work-title" in matched_signals
        or "similar-known-work-title" in matched_signals
    ):
        match_class, relevance = "known-work-or-identifier", 100
    elif (
        "known-doi-reference" in matched_signals
        or "known-arxiv-reference" in matched_signals
        or "known-arxiv-identifier" in matched_signals
    ):
        match_class, relevance = "known-work-reference", 95
    elif "mcp-directory-query" in matched_signals:
        match_class, relevance = "targeted-mcp-directory-result", 80
    elif "canonical-reference-url-query" in matched_signals:
        match_class, relevance = "canonical-reference-url-result", 80
    elif (
        "distinctive-identity-phrase" in matched_signals
        or "author-linked-identity" in matched_signals
    ):
        match_class, relevance = "identity-linked-identity", 90
    elif (
        "identity-linked-concept" in matched_signals
        or "distinctive-concept-anchor" in matched_signals
    ):
        match_class, relevance = "identity-linked-concept", 75
    elif matched_signals:
        match_class, relevance = "weak-identity-signal", 50
    else:
        match_class, relevance = "unmatched-review-lead", 0

    published = (
        result.get("published_date") or result.get("publication_date")
        or parse_date(result.get("published")) or result.get("date")
    )
    published = parse_date(published) if published else None

    evidence_urls = {clean_url}
    for doi in primary_dois:
        evidence_urls.add(normalise_url(f"https://doi.org/{doi}"))
    event_ids = sorted({
        event_id
        for evidence_url in evidence_urls
        for event_id in context["evidence_index"].get(evidence_url, [])
    })
    already_known = any(
        evidence_url in context["known_urls"] for evidence_url in evidence_urls
    ) or any(doi in context["known_ids"] for doi in primary_dois) or any(
        arxiv_id in context["known_ids"] for arxiv_id in primary_arxiv_ids
    )

    if event_ids:
        reference_status = "already-cited"
    elif already_known:
        reference_status = "already-registered"
    else:
        reference_status = "review-required"

    return {
        "provider": provider,
        "query_id": query["id"],
        "query": query["query"],
        "query_group": query["group"],
        "title": title or "(title unavailable)",
        "url": clean_url,
        "doi_values": sorted(primary_dois),
        "referenced_doi_values": sorted(referenced_dois),
        "primary_arxiv_ids": sorted(primary_arxiv_ids),
        "referenced_arxiv_ids": sorted(referenced_arxiv_ids),
        "published_date": published,
        "snippet": (
            str(result.get("public_description") or "")
            if provider == "Primary source page" else content[:1200]
        ),
        "provider_score": result.get("score"),
        "authorship_status": authorship_status,
        "detected_authors": detected_authors,
        "matched_signals": sorted(set(matched_signals)),
        "match_class": match_class,
        "relevance_score": relevance,
        "related_work_ids": sorted(work_ids),
        "reference_status": reference_status,
        "existing_event_ids": event_ids,
        "evidence_urls": sorted(item for item in evidence_urls if item),
    }


def candidate_key(observation: dict[str, Any]) -> str:
    if observation.get("doi_values"):
        return f"doi:{sorted(observation['doi_values'])[0]}"
    if observation.get("primary_arxiv_ids"):
        return f"arxiv:{sorted(observation['primary_arxiv_ids'])[0]}"
    return f"url:{observation['url']}"


def merge_observations(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for observation in observations:
        key = candidate_key(observation)
        current = merged.get(key)
        if current is None:
            current = {
                "candidate_id": f"discovery:{stable_fingerprint(key)[:16]}",
                "candidate_fingerprint": stable_fingerprint(key),
                "kind": "web-discovery-observation",
                "source_url": observation["url"],
                "source_urls": [],
                "title": observation["title"],
                "doi_values": [],
                "referenced_doi_values": [],
                "primary_arxiv_ids": [],
                "referenced_arxiv_ids": [],
                "published_date": observation["published_date"],
                "snippet": observation["snippet"],
                "provider_score": observation["provider_score"],
                "authorship_status": "not-provided",
                "matched_signals": [],
                "match_class": observation["match_class"],
                "relevance_score": observation["relevance_score"],
                "related_work_ids": [],
                "reference_status": observation["reference_status"],
                "existing_event_ids": [],
                "evidence_urls": [],
                "observed_by": [],
                "queries": [],
                "observations": [],
                "editorial_status": "not-assessed",
                "date_basis_note": (
                    "A discovery provider's publication date is provisional metadata. "
                    "Confirm the primary source and date basis before considering an SCF event."
                ),
            }
            merged[key] = current
        current["observed_by"] = sorted(set(current["observed_by"]) | {observation["provider"]})
        for field in (
            "doi_values", "referenced_doi_values", "primary_arxiv_ids",
            "referenced_arxiv_ids", "related_work_ids", "evidence_urls",
        ):
            current[field] = sorted(set(current[field]) | set(observation.get(field, [])))
        current["source_urls"] = sorted(set(current["source_urls"]) | {observation["url"]})
        current["matched_signals"] = sorted(
            set(current["matched_signals"]) | set(observation["matched_signals"])
        )
        current["existing_event_ids"] = sorted(
            set(current["existing_event_ids"]) | set(observation["existing_event_ids"])
        )
        if observation.get("query"):
            current["queries"].append({
                "provider": observation["provider"],
                "query_id": observation["query_id"],
                "query": observation["query"],
                "query_group": observation["query_group"],
            })
        current["observations"].append({
            "provider": observation["provider"],
            "url": observation["url"],
            "published_date": observation["published_date"],
            "provider_score": observation["provider_score"],
            "snippet": observation["snippet"],
            "authorship_status": observation.get("authorship_status", "not-provided"),
        })
        if observation.get("authorship_status") == "author-listed":
            current["authorship_status"] = "author-listed"
        elif (
            observation.get("authorship_status") == "other-authors-listed"
            and current["authorship_status"] == "not-provided"
        ):
            current["authorship_status"] = "other-authors-listed"
        if observation["reference_status"] == "already-cited":
            current["reference_status"] = "already-cited"
        elif (
            observation["reference_status"] == "already-registered"
            and current["reference_status"] == "review-required"
        ):
            current["reference_status"] = "already-registered"
        if observation["relevance_score"] > current["relevance_score"]:
            current["relevance_score"] = observation["relevance_score"]
            current["match_class"] = observation["match_class"]
        if not current["published_date"] and observation["published_date"]:
            current["published_date"] = observation["published_date"]
        if len(current["snippet"]) < len(observation["snippet"]):
            current["snippet"] = observation["snippet"]
    for item in merged.values():
        item["queries"] = sorted(
            item["queries"], key=lambda query: (query["provider"], query["query_id"])
        )
        item["observations"] = sorted(
            item["observations"], key=lambda item: (item["provider"], item["url"])
        )
    return sorted(
        merged.values(),
        key=lambda item: (
            item["reference_status"] != "review-required",
            -item["relevance_score"],
            item.get("published_date") or "",
            item["source_url"],
        ),
    )


def classify_candidate(candidate: dict[str, Any], context: dict[str, Any]) -> dict[str, str]:
    """Separate author-corpus traces from independent external-reception/application leads."""
    authorship = candidate.get("authorship_status", "not-provided")
    doi_values = set(candidate.get("doi_values", []))
    arxiv_ids = set(candidate.get("primary_arxiv_ids", []))
    registered_work_ids = {
        context["doi_to_work"][doi] for doi in doi_values
        if doi in context["doi_to_work"]
    }
    registered_work_ids.update(
        context["arxiv_to_work"][item] for item in arxiv_ids
        if item in context["arxiv_to_work"]
    )
    ownership = detect_source_ownership(candidate.get("source_url", ""), context)

    if authorship == "author-listed":
        return {
            "category": "author-corpus",
            "subcategory": "author-authored-publication",
            "confidence": "high",
            "basis": "OpenAlex or Crossref explicitly lists the canonical author in publication authorship metadata.",
        }
    if ownership:
        return {
            "category": "author-corpus",
            "subcategory": ownership["subclass"],
            "confidence": ownership["confidence"],
            "basis": ownership["basis"],
        }
    if registered_work_ids:
        return {
            "category": "author-corpus",
            "subcategory": "registered-author-work-or-release",
            "confidence": "high",
            "basis": "The discovered object's own DOI or arXiv identifier maps to a work in the canonical works or distribution registry.",
        }

    registry_application = looks_like_external_registry_or_application(candidate)
    if registry_application:
        subcategory, basis = registry_application
        return {
            "category": "external-registry-or-application",
            "subcategory": subcategory,
            "confidence": "medium",
            "basis": basis,
        }

    # A DOI/arXiv string is not automatically a DIO/ODI citation.
    # Only identifiers resolving to the canonical work registry count.
    references_known_work = bool(
        any(
            doi in context["doi_to_work"]
            for doi in candidate.get("referenced_doi_values", [])
            if isinstance(doi, str)
        )
        or any(
            arxiv_id in context["arxiv_to_work"]
            for arxiv_id in candidate.get("referenced_arxiv_ids", [])
            if isinstance(arxiv_id, str)
        )
        or "known-doi-reference" in candidate.get("matched_signals", [])
        or "known-arxiv-reference" in candidate.get("matched_signals", [])
    )
    if authorship == "other-authors-listed":
        if references_known_work:
            return {
                "category": "independent-external-reception",
                "subcategory": "externally-authored-work-referencing-dio-odi",
                "confidence": "high",
                "basis": "Structured publication metadata lists other authors and a referenced DOI/arXiv identifier resolves to a canonical DIO/ODI work.",
            }
        identity_related = bool(
            "core-identity-phrase" in candidate.get("matched_signals", [])
            or "distinctive-identity-phrase" in candidate.get("matched_signals", [])
            or "distinctive-concept-anchor" in candidate.get("matched_signals", [])
            or "identity-linked-concept" in candidate.get("matched_signals", [])
            or "identity-linked-identity" in candidate.get("matched_signals", [])
        )
        if identity_related:
            return {
                "category": "independent-external-reception",
                "subcategory": "externally-authored-identity-related-work",
                "confidence": "medium",
                "basis": "Structured publication metadata lists other authors and the primary source contains a DIO/ODI identity or concept signal; no canonical-work citation was verified.",
            }
    if references_known_work:
        return {
            "category": "unattributed-or-ambiguous",
            "subcategory": "unattributed-citation-or-reference-lead",
            "confidence": "low",
            "basis": "The page refers to a canonical work, but available metadata does not establish who authored or controls the page; it is not counted as independent external reception.",
        }
    return {
        "category": "unattributed-or-ambiguous",
        "subcategory": "author-attribution-or-relevance-unresolved",
        "confidence": "low",
        "basis": "The result is identity-related, but authorship, ownership, independent authorship, or a canonical-work reference is not established by available metadata.",
    }


def build_work_groups(candidates: list[dict[str, Any]], context: dict[str, Any]) -> list[dict[str, Any]]:
    """Group distinct discovered records by canonical work without collapsing their identifiers."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        for work_id in candidate.get("related_work_ids", []):
            grouped.setdefault(work_id, []).append(candidate)
    output = []
    for work_id, items in sorted(grouped.items()):
        identifiers = sorted({
            identifier
            for item in items
            for identifier in item.get("doi_values", []) + item.get("primary_arxiv_ids", [])
        })
        unique_ids = sorted({item["candidate_id"] for item in items})
        output.append({
            "work_id": work_id,
            "work_title": context.get("work_id_to_title", {}).get(work_id, work_id),
            "candidate_ids": unique_ids,
            "candidate_count": len(unique_ids),
            "identifiers": identifiers,
        })
    return output


def search_tavily(
    queries: list[dict[str, str]], api_key: str, max_results: int,
    mcp_max_results: int = 10,
) -> tuple[list[tuple[dict[str, Any], dict[str, str]]], dict[str, Any]]:
    observations: list[tuple[dict[str, Any], dict[str, str]]] = []
    errors: list[str] = []
    calls = 0
    reported_credits = 0.0
    usage_responses = 0
    for query in queries:
        query_limit = (
            mcp_max_results
            if query.get("group") == "mcp-directory-discovery"
            else max_results
        )
        try:
            payload = fetch_json(
                TAVILY_ENDPOINT,
                method="POST",
                headers={"Authorization": f"Bearer {api_key}"},
                payload={
                    "query": query["query"],
                    "search_depth": "basic",
                    "max_results": query_limit,
                    "topic": "general",
                    "include_answer": False,
                    "include_raw_content": False,
                    "include_published_date": True,
                    "include_usage": True,
                    "exclude_domains": [FIRST_PARTY_DOMAIN],
                },
            )
            calls += 1
            usage = payload.get("usage", {}) if isinstance(payload, dict) else {}
            credits = usage.get("credits") if isinstance(usage, dict) else None
            if isinstance(credits, (int, float)) and not isinstance(credits, bool):
                reported_credits += float(credits)
                usage_responses += 1
            results = payload.get("results", []) if isinstance(payload, dict) else []
            if not isinstance(results, list):
                raise DiscoveryError("Tavily response has no results array")
            observations.extend(
                (item, query) for item in results if isinstance(item, dict)
            )
        except DiscoveryError as exc:
            errors.append(f"{query['id']}: {exc}")
        time.sleep(0.25)
    return observations, {
        "provider": "Tavily Search",
        "enabled": True,
        "queries_attempted": len(queries),
        "requests_succeeded": calls,
        "raw_results": len(observations),
        "usage_credits_reported": reported_credits if usage_responses else None,
        "usage_responses": usage_responses,
        "usage_reporting_complete": usage_responses == calls,
        "errors": errors,
        "complete": not errors and calls == len(queries),
    }


def search_openalex(
    queries: list[dict[str, str]], max_results: int, email: str | None,
    api_key: str | None,
) -> tuple[list[tuple[dict[str, Any], dict[str, str]]], dict[str, Any]]:
    observations: list[tuple[dict[str, Any], dict[str, str]]] = []
    errors: list[str] = []
    selected = (
        [query for query in queries if query["group"] == "identity"][:3]
        + [query for query in queries if query["group"] == "concept-anchor"][:2]
        + [query for query in queries if query["group"] == "known-work-title"][:2]
        + [query for query in queries if query["group"] == "work-identifier"][:6]
        + [query for query in queries if query["group"] == "external-relationship"][:3]
    )
    for query in selected:
        params = {
            "search": query["query"].replace('"', ""),
            "per-page": str(max_results),
            "select": "id,doi,title,publication_date,authorships,primary_location,ids,type",
        }
        if email:
            params["mailto"] = email
        if api_key:
            params["api_key"] = api_key
        try:
            payload = fetch_json(f"{OPENALEX_ENDPOINT}?{urlencode(params)}")
            items = payload.get("results", []) if isinstance(payload, dict) else []
            if not isinstance(items, list):
                raise DiscoveryError("OpenAlex response has no results array")
            for item in items:
                if not isinstance(item, dict):
                    continue
                authorships = item.get("authorships", [])
                authors = [
                    author.get("author", {}).get("display_name", "")
                    for author in authorships if isinstance(author, dict)
                ]
                location = item.get("primary_location") or {}
                source = location.get("landing_page_url") or item.get("doi") or item.get("id") or ""
                if item.get("doi") and not source.startswith("http"):
                    source = f"https://doi.org/{item['doi']}"
                observations.append(({
                    "title": item.get("title") or "",
                    "url": source,
                    "doi": item.get("doi"),
                    "publication_date": item.get("publication_date"),
                    "description": "Authors: " + "; ".join(filter(None, authors)),
                }, query))
        except DiscoveryError as exc:
            errors.append(f"{query['id']}: {exc}")
    return observations, {
        "provider": "OpenAlex",
        "enabled": True,
        "queries_attempted": len(selected),
        "raw_results": len(observations),
        "errors": errors,
        "complete": not errors,
        "api_key_configured": bool(api_key),
    }


def search_crossref(
    queries: list[dict[str, str]], max_results: int, email: str | None
) -> tuple[list[tuple[dict[str, Any], dict[str, str]]], dict[str, Any]]:
    observations: list[tuple[dict[str, Any], dict[str, str]]] = []
    errors: list[str] = []
    selected = (
        [query for query in queries if query["group"] == "identity"][:3]
        + [query for query in queries if query["group"] == "concept-anchor"][:2]
        + [query for query in queries if query["group"] == "known-work-title"][:2]
        + [query for query in queries if query["group"] == "work-identifier"][:6]
        + [query for query in queries if query["group"] == "external-relationship"][:3]
    )
    for query in selected:
        params = {
            "query.bibliographic": query["query"].replace('"', ""),
            "rows": str(max_results),
            "select": "DOI,title,URL,type,published,published-online,published-print,created,author",
        }
        if email:
            params["mailto"] = email
        try:
            payload = fetch_json(f"{CROSSREF_ENDPOINT}?{urlencode(params)}")
            items = payload.get("message", {}).get("items", []) if isinstance(payload, dict) else []
            if not isinstance(items, list):
                raise DiscoveryError("Crossref response has no items array")
            for item in items:
                if not isinstance(item, dict):
                    continue
                title_value = item.get("title") or []
                title = title_value[0] if title_value else ""
                date_value = (
                    item.get("published-online") or item.get("published-print")
                    or item.get("published") or item.get("created")
                )
                author_values = item.get("author", [])
                authors = [
                    " ".join(filter(None, (person.get("given"), person.get("family"))))
                    for person in author_values if isinstance(person, dict)
                ]
                observations.append(({
                    "title": title,
                    "url": item.get("URL") or (
                        f"https://doi.org/{item['DOI']}" if item.get("DOI") else ""
                    ),
                    "doi": item.get("DOI"),
                    "published": parse_date(date_value),
                    "description": "Authors: " + "; ".join(filter(None, authors)),
                }, query))
        except DiscoveryError as exc:
            errors.append(f"{query['id']}: {exc}")
        time.sleep(1.05)
    return observations, {
        "provider": "Crossref",
        "enabled": True,
        "queries_attempted": len(selected),
        "raw_results": len(observations),
        "errors": errors,
        "complete": not errors,
    }


def build_report(
    profile: dict[str, Any],
    works: dict[str, Any],
    keywords: dict[str, Any],
    distributions: dict[str, Any],
    external_reception: dict[str, Any],
    application_mappings: dict[str, Any],
    feed: dict[str, Any],
    *,
    tavily_api_key: str | None = None,
    brave_api_key: str | None = None,
    now: datetime | None = None,
    research_genealogy: dict[str, Any] | None = None,
    provider_queries: dict[str, list[dict[str, str]]] | None = None,
    bing_webmaster_api_key: str | None = None,
    bing_webmaster_targets: list[str] | None = None,
    brave_admin_api_key: str | None = None,
    brave_search_paused: bool = False,
) -> dict[str, Any]:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    queries = build_search_queries(profile, works)
    if not queries:
        raise DiscoveryError("The discovery query profile produced no queries")

    identity_phrases = profile.get("identity_phrases", [])
    if not isinstance(identity_phrases, list):
        raise DiscoveryError("identity_phrases must be an array")
    concept_anchors = profile.get("concept_anchors", [])
    invalid_anchors = noncanonical_concept_anchors(concept_anchors, keywords)
    if invalid_anchors:
        raise DiscoveryError(
            "Concept anchors are not present in canonical keyword grammar: "
            + ", ".join(invalid_anchors)
        )

    author = works.get("author", {}) if isinstance(works.get("author"), dict) else {}
    context = build_known_context(
        works, distributions, external_reception, application_mappings, feed,
        research_genealogy=research_genealogy,
    )
    context["orcid_values"] = [author["orcid"]] if author.get("orcid") else []
    context["author_names"] = [author["name"]] if author.get("name") else []

    provider_checks: list[dict[str, Any]] = []
    provider_queries = provider_queries or {}
    tavily_queries = provider_queries.get("Tavily Search", queries)
    brave_queries = provider_queries.get("Brave Search (private discovery)", queries + build_brave_only_queries(profile, queries))
    active_queries = []
    for batch in (tavily_queries, brave_queries):
        for query in batch:
            if query not in active_queries:
                active_queries.append(query)
    raw_observations: list[tuple[dict[str, Any], dict[str, str], str]] = []

    if tavily_api_key:
        found, check = search_tavily(
            tavily_queries,
            tavily_api_key,
            int(profile.get("max_results_per_query", 5)),
            int(profile.get("max_results_per_mcp_query", 10)),
        )
        raw_observations.extend((item, query, "Tavily Search") for item, query in found)
        provider_checks.append(check)
    else:
        provider_checks.append({
            "provider": "Tavily Search",
            "enabled": False,
            "reason": "TAVILY_API_KEY is not configured",
            "complete": None,
        })

    if brave_api_key:
        found, check = search_brave_private(
            brave_queries,
            brave_api_key,
            int(profile.get("max_results_per_query", 5)),
            int(profile.get("max_results_per_mcp_query", 10)),
        )
        raw_observations.extend(
            (item, query, "Primary source page") for item, query in found
        )
        provider_checks.append(check)
    else:
        provider_checks.append({
            "provider": "Brave Search (private discovery)",
            "enabled": False,
            "reason": (
                "Brave Search API temporarily paused through 2026-12-31 (Europe/Prague)"
                if brave_search_paused else "BRAVE_SEARCH_API_KEY is not configured"
            ),
            "complete": None,
        })

    # OpenAlex and Crossref are intentionally excluded from direct discovery.
    # Their bibliographic metadata may be used in a separate downstream enrichment
    # step after a candidate has been found and its identity has been reviewed.
    for provider in ("OpenAlex", "Crossref"):
        provider_checks.append({
            "provider": provider,
            "enabled": False,
            "queries_attempted": 0,
            "raw_results": 0,
            "reason": "Excluded from direct discovery; reserved for downstream bibliographic enrichment",
            "complete": None,
        })

    # Verify actual outbound hyperlinks from independently fetched HTML. Search
    # snippets and URL mentions are never counted as backlinks.
    target_urls = canonical_link_targets(works, distributions, application_mappings)
    bing_reported_links: list[dict[str, Any]] = []
    if bing_webmaster_api_key and bing_webmaster_targets == []:
        provider_checks.append({
            "provider": "Bing Webmaster API",
            "enabled": True,
            "skipped": True,
            "queries_attempted": 0,
            "requests_succeeded": 0,
            "raw_results": 0,
            "reason": "Bing target-page rotation is not due in this run",
            "complete": True,
        })
    elif bing_webmaster_api_key:
        selected_bing_targets = (
            set(bing_webmaster_targets)
            if bing_webmaster_targets is not None
            else target_urls
        )
        bing_links, bing_check = bing_webmaster_backlinks.collect_inbound_links(
            bing_webmaster_api_key, selected_bing_targets, now=now,
        )
        provider_checks.append(bing_check)
        for link in bing_links:
            source_url = link.get("source_url", "")
            if not isinstance(source_url, str) or is_first_party_url(source_url):
                continue
            try:
                validate_public_http_url(source_url)
            except DiscoveryError:
                continue
            source_clean = normalise_url(source_url)
            target_clean = normalise_url(link.get("target_url", ""))
            if not source_clean or not target_clean:
                continue
            bing_reported_links.append({
                "provider": "Bing Webmaster API",
                "site_url": link.get("site_url", ""),
                "source_url": source_clean,
                "target_url": target_clean,
                "anchor_text": str(link.get("anchor_text") or "")[:300],
                "evidence_type": "bing-reported-inbound-link",
                "html_href_verified": False,
                "html_href_status": "not-checked",
                "reported_at": link.get("reported_at", now.isoformat().replace("+00:00", "Z")),
            })
    else:
        provider_checks.append({
            "provider": "Bing Webmaster API",
            "enabled": False,
            "queries_attempted": 0,
            "raw_results": 0,
            "reason": "BING_WEBMASTER_API_KEY is not configured",
            "complete": None,
        })

    verified_external_links: list[dict[str, str]] = []
    seen_source_pages: set[str] = set()
    source_pages_checked = 0
    source_pages_attempted = 0
    for item, query, provider in raw_observations:
        source_url = item.get("url") or item.get("source_url") or ""
        source_key = normalise_url(source_url)
        if not source_key or source_key in seen_source_pages or is_first_party_url(source_url):
            continue
        seen_source_pages.add(source_key)
        page = item if isinstance(item.get("links"), list) else None
        if page is None and provider == "Tavily Search" and source_pages_attempted < 100:
            source_pages_attempted += 1
            page = fetch_primary_page(source_url)
        if page:
            source_pages_checked += 1
            verified_external_links.extend(verify_page_links(
                page, source_url, target_urls, provider=provider,
                verified_at=now.isoformat().replace("+00:00", "Z"),
            ))
    unique_links = {
        (item["source_url"], item["target_url"], item["anchor_text"]): item
        for item in verified_external_links
    }
    verified_external_links = sorted(
        unique_links.values(),
        key=lambda item: (item["source_url"], item["target_url"], item["anchor_text"]),
    )

    # Bing is a separate backlink index. Keep its report distinct, then fetch
    # a bounded sample of reported source pages to independently confirm hrefs.
    bing_source_pages_attempted = 0
    bing_page_cache: dict[str, dict[str, Any] | None] = {}
    for link in bing_reported_links:
        source_url = link["source_url"]
        if source_url not in bing_page_cache and bing_source_pages_attempted < 50:
            bing_source_pages_attempted += 1
            bing_page_cache[source_url] = fetch_primary_page(source_url)
        page = bing_page_cache.get(source_url)
        if page is None:
            link["html_href_status"] = (
                "source-page-not-fetched-limit"
                if source_url not in bing_page_cache
                else "source-page-unavailable"
            )
            continue
        if source_url not in seen_source_pages:
            seen_source_pages.add(source_url)
            source_pages_checked += 1
        matches = verify_page_links(
            page, source_url, {link["target_url"]},
            provider="Bing Webmaster API + source HTML",
            verified_at=now.isoformat().replace("+00:00", "Z"),
        )
        if matches:
            link["html_href_verified"] = True
            link["html_href_status"] = "exact-href-confirmed"
            verified_external_links.extend(matches)
        else:
            link["html_href_status"] = "reported-by-bing-not-found-in-fetched-html"

    bing_source_pages_checked = sum(
        1 for page in bing_page_cache.values() if page is not None
    )
    unique_links = {
        (item["source_url"], item["target_url"], item["anchor_text"]): item
        for item in verified_external_links
    }
    verified_external_links = sorted(
        unique_links.values(),
        key=lambda item: (item["source_url"], item["target_url"], item["anchor_text"]),
    )

    resolved: list[dict[str, Any]] = []
    first_party_observations_excluded = 0
    for item, query, provider in raw_observations:
        source_url = item.get("url") or item.get("source_url") or ""
        if is_first_party_url(source_url):
            first_party_observations_excluded += 1
            continue
        candidate = resolve_result(
            item, provider=provider, query=query, context=context,
            identity_phrases=identity_phrases, concept_anchors=concept_anchors,
        )
        if candidate:
            resolved.append(candidate)

    candidates = merge_observations(resolved)
    for candidate in candidates:
        classification = classify_candidate(candidate, context)
        candidate["discovery_class"] = classification["category"]
        candidate["discovery_subclass"] = classification["subcategory"]
        candidate["classification_confidence"] = classification["confidence"]
        candidate["classification_basis"] = classification["basis"]
    work_groups = build_work_groups(candidates, context)
    classification_counts = {
        category: sum(1 for item in candidates if item["discovery_class"] == category)
        for category in (
            "author-corpus",
            "independent-external-reception",
            "external-registry-or-application",
            "unattributed-or-ambiguous",
        )
    }
    web_checks = [
        check for check in provider_checks
        if check["provider"] in {"Tavily Search", "Brave Search (private discovery)"}
    ]
    web_configured = bool(tavily_api_key or brave_api_key)
    completed_web = [
        check["provider"] for check in web_checks if check.get("complete") is True
    ]
    web_enabled = bool(completed_web)
    # Bibliographic indexes are not direct discovery providers in this collector.
    scholarly_enabled = False
    scholarly_complete = False
    completed_scholarly: list[str] = []
    incomplete_providers = [
        check["provider"] for check in provider_checks
        if check.get("enabled") and check.get("complete") is False
    ]
    coverage_level = "general-web-only" if web_enabled else "no-complete-provider"

    if web_configured and not web_enabled:
        coverage_limitation = (
            "The configured general-web provider(s) did not complete all queries. "
            "This run has no complete general-web coverage."
        )
    elif not web_configured:
        coverage_limitation = (
            "No general-web provider is configured. OpenAlex and Crossref are "
            "intentionally excluded from direct discovery and are reserved for "
            "downstream bibliographic enrichment after candidate identification."
        )
    elif incomplete_providers:
        coverage_limitation = (
            f"General-web coverage completed through {', '.join(completed_web)}, "
            f"but provider gaps remain: {', '.join(incomplete_providers)}. "
            "See provider checks for details."
        )
    else:
        coverage_limitation = None

    errors = [
        {"source": check["provider"], "error": error}
        for check in provider_checks for error in check.get("errors", [])
    ]

    tavily_check = next(
        (item for item in provider_checks if item.get("provider") == "Tavily Search"),
        {},
    )
    brave_check = next(
        (item for item in provider_checks if item.get("provider") == "Brave Search (private discovery)"),
        {},
    )
    usage_telemetry: dict[str, Any] = {
        "tavily": {
            "enabled": bool(tavily_api_key),
            "successful_requests": tavily_check.get("requests_succeeded", 0),
            "credits_reported_this_run": tavily_check.get("usage_credits_reported"),
            "usage_responses": tavily_check.get("usage_responses", 0),
            "usage_reporting_complete": tavily_check.get("usage_reporting_complete", False),
            "billing_note": (
                "Credits are summed from Tavily's usage.credits response field; "
                "no monetary conversion is inferred."
            ),
        },
        "brave_search": {
            "enabled": bool(brave_api_key),
            "successful_search_requests_this_run": brave_check.get("requests_succeeded", 0),
            "rate_limit_snapshot": brave_check.get("rate_limit_snapshot"),
            "billing_note": (
                "Successful Web Search API requests are counted for this run. "
                "Plan-specific monthly usage is reported separately when an Admin API key is configured."
            ),
        },
        "brave_admin": {
            "enabled": False,
            "reason": "BRAVE_ADMIN_API_KEY is not configured",
        },
    }
    if brave_admin_api_key:
        try:
            usage_telemetry["brave_admin"] = {
                "enabled": True,
                **brave_admin_usage.fetch_monthly_usage(brave_admin_api_key, now=now),
            }
        except brave_admin_usage.BraveAdminUsageError as exc:
            usage_telemetry["brave_admin"] = {
                "enabled": True,
                "complete": False,
                "errors": [str(exc)],
            }

    # This collector is for general-web discovery only. Bibliographic indexes
    # cannot substitute for an incomplete or unconfigured web search.
    scan_complete = web_enabled
    scan_status = (
        "complete" if scan_complete and not errors
        else "complete-with-provider-gaps" if scan_complete
        else "incomplete"
    )
    return {
        "report_version": "0.4.0",
        "generated_at": now.isoformat(),
        "query_profile_version": profile.get("profile_version"),
        "query_count": len(active_queries),
        "queries": active_queries,
        "coverage": {
            "general_web_search_configured": web_configured,
            "general_web_search_enabled": web_enabled,
            "general_web_search_providers_completed": completed_web,
            "scholarly_indexes_enabled": scholarly_enabled,
            "scholarly_indexes_complete": scholarly_complete,
            "coverage_level": coverage_level,
            "limitation": coverage_limitation,
        },
        "policy": {
            "first_party_domain_excluded": FIRST_PARTY_DOMAIN,
            "first_party_observations_excluded": first_party_observations_excluded,
            "review_required": True,
            "automatic_scf_writes": False,
            "automatic_registry_writes": False,
            "search_result_is_primary_evidence": False,
            "brave_results_are_transient_url_locators_only": True,
            "brave_search_metadata_is_not_published": True,
            "primary_page_metadata_is_fetched_from_source": True,
            "author_name_alone_is_sufficient": False,
            "exact_url_and_identifier_matching": True,
            "provider_observations_are_deduplicated": True,
            "source_platforms_are_not_preselected": True,
            "direct_discovery_providers": ["Tavily Search", "Brave Search (private discovery)"],
            "openalex_crossref_direct_discovery": False,
            "openalex_crossref_role": "downstream bibliographic enrichment only",
        },
        "classification_summary": classification_counts,
        "work_groups": work_groups,
        "stats": {
            "providers_configured": sum(1 for check in provider_checks if check.get("enabled")),
            "raw_observations": len(raw_observations),
            "relevant_observations": len(resolved),
            "unique_candidates": len(candidates),
            "source_pages_attempted_for_links": source_pages_attempted,
            "source_pages_checked_for_links": source_pages_checked,
            "verified_external_hyperlinks": len(verified_external_links),
            "bing_inbound_links_reported": len(bing_reported_links),
            "bing_source_pages_attempted": bing_source_pages_attempted,
            "bing_source_pages_checked": bing_source_pages_checked,
            "bing_inbound_links_html_confirmed": sum(
                1 for link in bing_reported_links if link.get("html_href_verified")
            ),
            "external_source_domains_count": len({
                (urlparse(link["source_url"]).hostname or "").casefold()
                for link in verified_external_links
                if urlparse(link["source_url"]).hostname
            }),
            "verified_links_by_provider": {
                provider: sum(
                    1 for link in verified_external_links
                    if link.get("provider") == provider
                )
                for provider in sorted({
                    link.get("provider", "") for link in verified_external_links
                })
            },
            "provider_yield": {
                provider: {
                    "raw_observations": sum(1 for _, _, source in raw_observations if source == provider),
                    "candidates": sum(1 for candidate in candidates if provider in candidate.get("observed_by", [])),
                    "verified_hyperlinks": sum(1 for link in verified_external_links if link.get("provider") == provider),
                    "reported_inbound_links": (
                        len(bing_reported_links) if provider == "Bing Webmaster API" else 0
                    ),
                }
                for provider in sorted(
                    {source for _, _, source in raw_observations}
                    | {link.get("provider", "") for link in verified_external_links}
                    | {"Bing Webmaster API"}
                )
            },
            "review_required": sum(
                1 for candidate in candidates
                if candidate["reference_status"] == "review-required"
            ),
            "already_registered": sum(
                1 for candidate in candidates
                if candidate["reference_status"] == "already-registered"
            ),
            "already_cited": sum(
                1 for candidate in candidates
                if candidate["reference_status"] == "already-cited"
            ),
            "author_corpus": classification_counts["author-corpus"],
            "independent_external_reception": classification_counts["independent-external-reception"],
            "external_registry_or_application": classification_counts["external-registry-or-application"],
            "unattributed_or_ambiguous": classification_counts["unattributed-or-ambiguous"],
        },
        "provider_checks": provider_checks,
        "usage_telemetry": usage_telemetry,
        "verified_external_links": verified_external_links,
        "bing_reported_links": bing_reported_links,
        "candidates": candidates,
        "errors": errors,
        "scan_complete": scan_complete,
        "scan_status": scan_status,
    }


def render_markdown(report: dict[str, Any]) -> str:
    coverage = report["coverage"]
    lines = [
        "# SCF discovery intake",
        "",
        f"Generated: {report['generated_at']}",
        f"Query profile: {report.get('query_profile_version') or 'unknown'}",
        f"Queries generated: **{report['query_count']}**",
        f"Coverage: **{coverage['coverage_level']}**",
        f"Run status: **{report.get('scan_status', 'unknown')}**",
        "",
        "> Discovery output is a review queue, not a record of verified reception, citation, endorsement, adoption, or implementation.",
        "",
        f"Raw observations: **{report['stats']['raw_observations']}**  ",
        f"Relevant observations: **{report['stats']['relevant_observations']}**  ",
        f"Unique candidates: **{report['stats']['unique_candidates']}**  ",
        f"Review required: **{report['stats']['review_required']}**  ",
        f"Already registered: **{report['stats']['already_registered']}**  ",
        f"Already cited: **{report['stats']['already_cited']}**",
        "",
    ]
    usage = report.get("usage_telemetry", {})
    tavily_usage = usage.get("tavily", {})
    brave_usage = usage.get("brave_search", {})
    lines.extend([
        "## API usage telemetry",
        "",
        "| Provider | Current run / period | Usage measure |",
        "|---|---:|---|",
        f"| Tavily Search | {tavily_usage.get('successful_requests', 0)} successful requests | "
        f"{tavily_usage.get('credits_reported_this_run') if tavily_usage.get('credits_reported_this_run') is not None else 'credits not reported'} credits this run |",
        f"| Brave Web Search | {brave_usage.get('successful_search_requests_this_run', 0)} successful requests | request count; not a monetary charge |",
    ])
    brave_admin = usage.get("brave_admin", {})
    if brave_admin.get("enabled") and brave_admin.get("usage_totals"):
        totals = brave_admin["usage_totals"]
        lines.append(
            f"| Brave Admin API | {brave_admin.get('period_start')}–{brave_admin.get('period_end')} | "
            f"{totals.get('requests')} requests; {totals.get('queries')} queries; "
            f"{totals.get('input_tokens')} input / {totals.get('output_tokens')} output tokens |"
        )
    else:
        status = (
            "enabled, but unavailable"
            if brave_admin.get("enabled")
            else "disabled (optional secret not configured)"
        )
        lines.append(f"| Brave Admin API | {status} | month-to-date usage not available |")
    lines.append("")
    if brave_admin.get("enabled") and brave_admin.get("by_endpoint_and_plan"):
        lines.append("Brave usage by endpoint and plan:")
        for item in brave_admin["by_endpoint_and_plan"]:
            plan = item.get("plan", {})
            billed_on = ", ".join(plan.get("billed_on", [])) or "not supplied"
            lines.append(
                f"- {item['endpoint']} / {plan.get('name') or item['plan_id']}: "
                f"requests={item.get('requests')}, queries={item.get('queries')}, "
                f"tokens={item.get('input_tokens')}/{item.get('output_tokens')}; "
                f"billed on: {billed_on}"
            )
        lines.append("")
    for error in brave_admin.get("errors", []):
        lines.append(f"Brave Admin API usage error: {error}")
    if brave_admin.get("enabled") and brave_admin.get("scope_note"):
        lines.append(brave_admin["scope_note"])
    if brave_admin.get("enabled") and brave_admin.get("billing_note"):
        lines.append(brave_admin["billing_note"])
    lines.append("")
    lines.extend([
        "## Classification overview",
        "",
        "| Discovery class | Candidates | Interpretation |",
        "|---|---:|---|",
        f"| Author corpus and distributions | **{report['classification_summary']['author-corpus']}** | Author-authored outputs, author-maintained pages, profiles, and distribution traces |",
        f"| Independent external reception | **{report['classification_summary']['independent-external-reception']}** | Externally authored items; require primary-source verification |",
        f"| External registries or applications | **{report['classification_summary']['external-registry-or-application']}** | Potential third-party registrations or implementations, not confirmed adoption |",
        f"| Unattributed / ambiguous | **{report['classification_summary']['unattributed-or-ambiguous']}** | Identity-related leads without sufficient attribution or relationship evidence |",
        "",
    ])
    if report["classification_summary"]["independent-external-reception"] == 0:
        lines.extend([
            "**No independent external-reception candidate was identified in this run.** The current results primarily describe the author's own publication and distribution footprint.",
            "",
        ])
    if report["classification_summary"]["external-registry-or-application"] == 0:
        lines.extend([
            "No distinct third-party registry or application record was identified in this run.",
            "",
        ])
    if report.get("work_groups"):
        lines.extend(["## Canonical-work clusters", ""])
        for group in report["work_groups"]:
            identifiers = ", ".join(group["identifiers"]) or "no persistent identifier resolved"
            lines.append(
                f"- **{group['work_title']}** ({group['work_id']}) — "
                f"{group['candidate_count']} distinct record(s); identifiers: {identifiers}"
            )
        lines.append("")
    if coverage.get("limitation"):
        lines.extend([f"**Coverage limitation:** {coverage['limitation']}", ""])
    lines.extend([
        "## Bing Webmaster API inbound-link reports",
        "",
        f"Links reported by Bing: **{report['stats'].get('bing_inbound_links_reported', 0)}**  ",
        f"Reported source pages fetched: **{report['stats'].get('bing_source_pages_checked', 0)}**  ",
        f"Reports independently confirmed in current HTML: **{report['stats'].get('bing_inbound_links_html_confirmed', 0)}**",
        "",
    ])
    if report.get("bing_reported_links"):
        for link in report["bing_reported_links"]:
            lines.append(
                f"- [{link['anchor_text'] or 'linked page'}]({link['target_url']}) "
                f"from [{link['source_url']}]({link['source_url']}) "
                f"(Bing report; HTML status: {link['html_href_status']})"
            )
    else:
        lines.append("No Bing Webmaster inbound-link records were returned for verified site properties.")
    lines.append("")
    lines.extend([
        "## Verified external hyperlinks",
        "",
        f"Primary source pages fetched for link verification: **{report['stats'].get('source_pages_checked_for_links', 0)}**  ",
        f"Exact canonical-target hyperlinks found: **{report['stats'].get('verified_external_hyperlinks', 0)}**",
        "",
    ])
    if report.get("verified_external_links"):
        for link in report["verified_external_links"]:
            lines.append(
                f"- [{link['anchor_text'] or 'linked target'}]({link['target_url']}) "
                f"on [{link['source_url']}]({link['source_url']}) "
                f"(provider: {link['provider']}; verified from HTML href)"
            )
    else:
        lines.append("No exact hyperlinks to the current canonical target inventory were verified in the fetched source pages.")
    lines.append("")
    lines.extend([
        "## Provider yield",
        "",
        "| Source | Raw observations | Review candidates | Reported inbound links | HTML-confirmed hyperlinks |",
        "|---|---:|---:|---:|---:|",
    ])
    for provider, metrics in report["stats"].get("provider_yield", {}).items():
        lines.append(
            f"| {provider} | {metrics['raw_observations']} | "
            f"{metrics['candidates']} | {metrics.get('reported_inbound_links', 0)} | "
            f"{metrics['verified_hyperlinks']} |"
        )
    lines.extend([
        "",
        f"Distinct external source domains with verified hyperlinks: **{report['stats'].get('external_source_domains_count', 0)}**",
        "",
        "## Provider checks",
        "",
    ])
    for check in report["provider_checks"]:
        lines.append(
            f"- **{check['provider']}** — "
            f"{'enabled' if check.get('enabled') else 'disabled'}; "
            f"queries: {check.get('queries_attempted', 0)}; "
            f"successful requests: {check.get('requests_succeeded', 'n/a')}; "
            f"raw observations: {check.get('raw_results', 0)}; "
            f"complete: {check.get('complete')}"
        )
        for error in check.get("errors", []):
            lines.append(f"  - Error: {error}")
    lines.extend(["", "## Query profile used", ""])
    for query in report["queries"]:
        lines.append(f"- {query['id']} ({query['group']}): {query['query']}")
    lines.extend(["", "## Discovery candidates", ""])
    if not report["candidates"]:
        lines.append("No candidates passed the deterministic relevance filters.")
    for item in report["candidates"]:
        lines.extend([
            f"### {item['title']}",
            "",
            f"- Candidate ID: {item['candidate_id']}",
            f"- Discovery class: **{item.get('discovery_class', 'unclassified')} / {item.get('discovery_subclass', 'unclassified')}** (confidence: {item.get('classification_confidence', 'unknown')})",
            f"- Classification basis: {item.get('classification_basis', 'not available')}",
            f"- Match class: **{item['match_class']}** (heuristic relevance {item['relevance_score']}/100)",
            f"- Matched signals: {', '.join(item['matched_signals'])}",
            f"- Reference status: **{item['reference_status']}**",
            f"- Related canonical works: {', '.join(item['related_work_ids']) or 'not resolved'}",
            f"- DOI: {', '.join(item['doi_values']) or 'not identified'}",
            f"- Referenced DOI(s): {', '.join(item.get('referenced_doi_values', [])) or 'none identified'}",
            f"- Primary arXiv ID(s): {', '.join(item.get('primary_arxiv_ids', [])) or 'none identified'}",
            f"- Publication date (provisional): {item.get('published_date') or 'not supplied'}",
            f"- Candidate URL: {item['source_url']}",
            f"- Source URLs observed: {', '.join(item.get('source_urls', [])) or item['source_url']}",
            f"- Observed by: {', '.join(item['observed_by'])}",
            f"- Existing SCF events: {', '.join(item['existing_event_ids']) or 'none found by exact URL'}",
            f"- Queries: {', '.join(query['query_id'] for query in item['queries']) or 'not retained for private discovery'}",
            f"- Snippet: {item.get('snippet') or 'not supplied'}",
            "",
        ])
    lines.extend([
        "## Editorial and provenance boundary",
        "",
        "- Search rankings and snippets are discovery signals only; inspect the primary source before assessing relevance.",
        "- A match to an author name, generic acronym, or unlinked concept anchor is not sufficient by itself.",
        "- OpenAlex and Crossref are not queried for discovery; they are reserved for downstream bibliographic enrichment.",
        "- Exact DOI, canonical URL, or title matches are used for deduplication and existing-record lookup; topical similarity is not treated as identity.",
        "- A search result does not establish citation, independent review, endorsement, uptake, implementation, or a material semantic change.",
        "- Publication dates supplied by an index remain provisional until checked against the primary record.",
        "- The collector does not assign SCF event IDs, mutate any registry, change the SCF event feed, increment the feed version, create an archive, or deploy the site.",
        "- The collector does not crawl full pages in this version; it stores short provider snippets and public metadata for human triage.",
        "",
    ])
    if report["errors"]:
        lines.extend(["## Incomplete providers", ""])
        for error in report["errors"]:
            lines.append(f"- **{error['source']}**: {error['error']}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="scf-discovery-output")
    parser.add_argument("--rotation-state", default="discovery/rotation-state.json")
    parser.add_argument("--force-full-sweep", action="store_true")
    args = parser.parse_args()

    try:
        profile = read_json("discovery/query-profile.json")
        works = read_json("metadata/works.json")
        keywords = read_json("metadata/keywords.json")
        distributions = read_json("metadata/distributions.json")
        external_reception = read_json("metadata/external-reception.json")
        application_mappings = read_json("metadata/application-mappings.json")
        research_genealogy = read_json("metadata/research-genealogy.json")
        feed = read_json("semantic-change-feed/events.json")
        state_path = Path(args.rotation_state)
        if state_path.exists():
            rotation_state = json.loads(state_path.read_text(encoding="utf-8"))
            if not isinstance(rotation_state, dict) or rotation_state.get("version") != scf_query_rotation.STATE_VERSION:
                raise DiscoveryError("Unsupported or malformed query rotation state")
        else:
            rotation_state = scf_query_rotation.empty_state()

        all_queries = build_search_queries(profile, works)
        tavily_key = os.environ.get("TAVILY_API_KEY")
        brave_search_paused = brave_search_is_paused()
        brave_key = None if brave_search_paused else os.environ.get("BRAVE_SEARCH_API_KEY")
        brave_admin_key = os.environ.get("BRAVE_ADMIN_API_KEY")
        bing_key = os.environ.get("BING_WEBMASTER_API_KEY")
        provider_batches: dict[str, list[dict[str, str]]] = {}
        inventories: dict[str, list[dict[str, str]]] = {}
        provider_full_sweeps: dict[str, bool] = {}
        bing_target_inventory: list[dict[str, str]] = []
        if bing_key:
            canonical_targets = canonical_link_targets(
                works, distributions, application_mappings
            )
            first_party_targets = sorted({
                normalise_url(target) for target in canonical_targets
                if is_first_party_url(target) and normalise_url(target)
            })
            bing_target_inventory = [
                {
                    "id": f"bing-target-{stable_fingerprint(target)[:16]}",
                    "query": target,
                    "group": "bing-target-pages",
                }
                for target in first_party_targets
            ]
        if tavily_key:
            provider = "Tavily Search"
            provider_full_sweeps[provider] = (
                args.force_full_sweep
                or scf_query_rotation.full_sweep_due(rotation_state, provider)
            )
            provider_batches[provider] = scf_query_rotation.select_due_queries(
                all_queries, rotation_state, provider,
                force_full_sweep=provider_full_sweeps[provider],
            )
            inventories[provider] = all_queries
        if brave_key:
            provider = "Brave Search (private discovery)"
            brave_inventory = all_queries + build_brave_only_queries(profile, all_queries)
            provider_full_sweeps[provider] = (
                args.force_full_sweep
                or scf_query_rotation.full_sweep_due(rotation_state, provider)
            )
            provider_batches[provider] = scf_query_rotation.select_due_queries(
                brave_inventory, rotation_state, provider,
                force_full_sweep=provider_full_sweeps[provider],
            )
            inventories[provider] = brave_inventory
        if bing_key and bing_target_inventory:
            provider = "Bing Webmaster API"
            provider_full_sweeps[provider] = (
                args.force_full_sweep
                or scf_query_rotation.full_sweep_due(rotation_state, provider)
            )
            selected_bing_targets = scf_query_rotation.select_due_queries(
                bing_target_inventory,
                rotation_state,
                provider,
                force_full_sweep=provider_full_sweeps[provider],
            )
            inventories[provider] = bing_target_inventory
            if selected_bing_targets:
                provider_batches[provider] = selected_bing_targets

        report = build_report(
            profile, works, keywords, distributions, external_reception,
            application_mappings, feed,
            research_genealogy=research_genealogy,
            tavily_api_key=tavily_key,
            brave_api_key=brave_key,
            provider_queries=provider_batches,
            bing_webmaster_api_key=bing_key,
            bing_webmaster_targets=(
                [item["query"] for item in provider_batches.get("Bing Webmaster API", [])]
                if bing_key else None
            ),
            brave_admin_api_key=brave_admin_key,
            brave_search_paused=brave_search_paused,
        )
        for provider, attempted in provider_batches.items():
            rotation_state = scf_query_rotation.set_inventory_sizes(
                rotation_state, provider, inventories[provider]
            )
            check = next((item for item in report["provider_checks"] if item["provider"] == provider), {})
            rotation_state = scf_query_rotation.record_provider_result(
                rotation_state, provider, attempted,
                success=check.get("complete") is True,
                inventory_queries=inventories[provider],
                full_sweep=provider_full_sweeps[provider],
            )
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(rotation_state, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except DiscoveryError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "scf-discovery-candidates.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "scf-discovery-candidates.md").write_text(
        render_markdown(report), encoding="utf-8"
    )
    if not report["scan_complete"]:
        print("Discovery scan incomplete; inspect provider errors.", file=sys.stderr)
        return 1
    if not report["coverage"]["general_web_search_enabled"]:
        print(
            "No complete general-web scan is available; configure "
            "TAVILY_API_KEY or BRAVE_SEARCH_API_KEY.",
            file=sys.stderr,
        )
    print(
        f"Discovery scan complete: {report['stats']['unique_candidates']} "
        "unique review candidates."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
