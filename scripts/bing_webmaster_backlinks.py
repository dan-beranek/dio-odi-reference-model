"""Optional Bing Webmaster Tools inbound-link discovery.

Uses the supported JSON/HTTP API only. API-key values are never included in
exceptions, log messages or returned report objects.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

API_ROOT = "https://ssl.bing.com/webmaster/api.svc/json/"
USER_AGENT = "DIO-ODI-SCF-Discovery/0.1 (+https://vocab.danielberanek.cz/)"
MAX_RESPONSE_BYTES = 4_000_000


class BingWebmasterError(RuntimeError):
    """Raised when a Bing Webmaster API response cannot be trusted."""


def fetch_bing_json(
    method: str,
    params: dict[str, Any],
    api_key: str,
    *,
    timeout: int = 25,
) -> Any:
    """Call the JSON API without ever including the API key in error text."""
    if not api_key or not isinstance(api_key, str):
        raise BingWebmasterError("Bing Webmaster API key is missing")
    query = {"apikey": api_key, **{key: str(value) for key, value in params.items()}}
    url = API_ROOT + method + "?" + urlencode(query)
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        raise BingWebmasterError(f"Bing Webmaster API returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError):
        raise BingWebmasterError("Bing Webmaster API request failed") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise BingWebmasterError("Bing Webmaster API response exceeded the size limit")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BingWebmasterError("Bing Webmaster API returned invalid JSON") from None


def _unwrap(payload: Any) -> Any:
    if isinstance(payload, dict) and "d" in payload:
        return payload["d"]
    return payload


def _site_url_matches_target(site_url: str, target_url: str) -> bool:
    """Match URL origin and path scope; avoid unsafe string-prefix lookalikes."""
    try:
        site = urlparse(site_url)
        target = urlparse(target_url)
        if (
            site.scheme.casefold() not in {"http", "https"}
            or target.scheme.casefold() != site.scheme.casefold()
            or not site.hostname
            or not target.hostname
            or site.username is not None
            or site.password is not None
            or target.username is not None
            or target.password is not None
        ):
            return False
        if site.hostname.casefold().removeprefix("www.") != target.hostname.casefold().removeprefix("www."):
            return False
        if (site.port or (443 if site.scheme == "https" else 80)) != (
            target.port or (443 if target.scheme == "https" else 80)
        ):
            return False
        prefix = site.path.rstrip("/")
        path = target.path or "/"
        return not prefix or path == prefix or path.startswith(prefix + "/")
    except ValueError:
        return False


def collect_inbound_links(
    api_key: str,
    canonical_targets: set[str],
    *,
    now: datetime | None = None,
    max_targets: int = 120,
    max_pages_per_target: int = 50,
    request_json: Callable[..., Any] = fetch_bing_json,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Collect inbound-link reports for canonical pages on verified Bing properties."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    reported_at = now.isoformat().replace("+00:00", "Z")
    errors: list[str] = []
    calls = 0
    pages_read = 0
    links: list[dict[str, Any]] = []

    try:
        raw_sites = _unwrap(request_json("GetUserSites", {}, api_key))
        if not isinstance(raw_sites, list):
            raise BingWebmasterError("Bing Webmaster API GetUserSites response is malformed")
    except BingWebmasterError as exc:
        return [], {
            "provider": "Bing Webmaster API",
            "enabled": True,
            "queries_attempted": 0,
            "requests_succeeded": 0,
            "raw_results": 0,
            "verified_sites": 0,
            "target_pages_queried": 0,
            "source_links_reported": 0,
            "errors": [str(exc)],
            "complete": False,
        }

    verified_sites = [
        site for site in raw_sites
        if isinstance(site, dict)
        and site.get("IsVerified") is True
        and isinstance(site.get("Url"), str)
        and site["Url"].strip()
    ]
    targets = sorted({
        target.split("#", 1)[0]
        for target in canonical_targets
        if isinstance(target, str) and target.startswith(("http://", "https://"))
    })
    target_site_pairs: list[tuple[str, str]] = []
    for target in targets:
        for site in verified_sites:
            site_url = site["Url"].strip()
            if _site_url_matches_target(site_url, target):
                target_site_pairs.append((site_url, target))
                break
    target_site_pairs = target_site_pairs[:max_targets]

    for site_url, target_url in target_site_pairs:
        page_index = 0
        total_pages = 1
        while page_index < total_pages and page_index < max_pages_per_target:
            try:
                payload = _unwrap(request_json(
                    "GetUrlLinks",
                    {"siteUrl": site_url, "link": target_url, "page": page_index},
                    api_key,
                ))
                calls += 1
                if not isinstance(payload, dict):
                    raise BingWebmasterError("GetUrlLinks response is malformed")
                details = payload.get("Details", [])
                if not isinstance(details, list):
                    raise BingWebmasterError("GetUrlLinks details are malformed")
                try:
                    total_pages = max(1, int(payload.get("TotalPages", 1)))
                except (TypeError, ValueError):
                    raise BingWebmasterError("GetUrlLinks page count is malformed")
                pages_read += 1
                for item in details:
                    if not isinstance(item, dict):
                        continue
                    source = item.get("Url")
                    if not isinstance(source, str) or not source.strip():
                        continue
                    links.append({
                        "provider": "Bing Webmaster API",
                        "site_url": site_url,
                        "source_url": source.strip(),
                        "target_url": target_url,
                        "anchor_text": str(item.get("AnchorText") or "").strip()[:300],
                        "evidence_type": "bing-reported-inbound-link",
                        "html_href_verified": False,
                        "reported_at": reported_at,
                    })
                page_index += 1
            except BingWebmasterError as exc:
                errors.append(f"{target_url}: {exc}")
                break
        if page_index < total_pages:
            errors.append(
                f"{target_url}: pagination limit reached ({max_pages_per_target} pages)"
            )

    unique = {
        (item["source_url"], item["target_url"], item["anchor_text"]): item
        for item in links
    }
    links = sorted(
        unique.values(),
        key=lambda item: (item["source_url"], item["target_url"], item["anchor_text"]),
    )
    check = {
        "provider": "Bing Webmaster API",
        "enabled": True,
        "queries_attempted": len(target_site_pairs),
        "requests_succeeded": calls + 1,
        "api_pages_read": pages_read,
        "verified_sites": len(verified_sites),
        "target_pages_queried": len(target_site_pairs),
        "raw_results": len(links),
        "source_links_reported": len(links),
        "errors": errors,
        "complete": not errors,
    }
    if not verified_sites:
        check["reason"] = "No verified Bing Webmaster site properties are available to this API key"
    elif not target_site_pairs:
        check["reason"] = "No canonical DIO/ODI target URLs fall within the verified Bing site properties"
    elif len(targets) > max_targets and len(target_site_pairs) >= max_targets:
        check["reason"] = f"Target query limit reached ({max_targets})"
        check["complete"] = False
    return links, check
