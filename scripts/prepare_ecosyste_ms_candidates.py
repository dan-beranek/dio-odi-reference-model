#!/usr/bin/env python3
"""Read-only, review-only discovery through Ecosyste.ms Science and Papers APIs."""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "discovery" / "ecosyste-ms-profile.json"
USER_AGENT = "DIO-ODI-Ecosystems-Discovery/0.1 (+https://vocab.danielberanek.cz/)"
MAX_BODY_BYTES = 12_000_000
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
STRONG_TERMS = (
    "dio/odi", "dio-odi", "digital identity optimization",
    "ontology of digital identity", "dan-beranek/dio-odi-reference-model",
    "dan-beranek/dio-odi-mcp",
)
SEED_PAGE_SIZE = 100
DEFAULT_MAX_SEED_PAGES = 1200
DEFAULT_CHECKPOINT_EVERY = 25
SEED_CHECKPOINT_VERSION = "0.1.0"


class ApiError(RuntimeError):
    def __init__(self, service: str, message: str, status: int | None = None):
        super().__init__(message)
        self.service = service
        self.status = status


class ApiClient:
    def __init__(self, service: str, base: str, timeout: int = 25):
        self.service, self.base, self.timeout = service, base.rstrip("/"), timeout
        self.requests = 0
        self.not_found = 0

    def get(self, path: str = "", params: dict[str, Any] | None = None) -> Any:
        url = self.base + ("/" + path.lstrip("/") if path else "")
        if params:
            url += "?" + urlencode({k: v for k, v in params.items() if v is not None})
        last_error: Exception | None = None
        for attempt in range(3):
            request = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
            self.requests += 1
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    body = response.read(MAX_BODY_BYTES + 1)
                    if len(body) > MAX_BODY_BYTES:
                        raise ApiError(self.service, "Response exceeded the 12 MiB limit")
                    try:
                        return json.loads(body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise ApiError(self.service, "Service returned invalid JSON") from exc
            except HTTPError as exc:
                status, retry_after = exc.code, exc.headers.get("Retry-After")
                exc.close()
                if status == 404:
                    self.not_found += 1
                    return None
                if status == 429 or status >= 500:
                    last_error = ApiError(self.service, f"HTTP {status}", status)
                    if attempt < 2:
                        try:
                            delay = min(30.0, max(1.0, float(retry_after))) if retry_after else 2 ** attempt
                        except ValueError:
                            delay = 2 ** attempt
                        time.sleep(delay)
                        continue
                raise ApiError(self.service, f"HTTP {status}", status) from exc
            except (URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise ApiError(self.service, f"Connection failure: {type(exc).__name__}") from exc
        raise ApiError(self.service, "Request failed after retries") from last_error


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ApiError("local", f"Cannot read {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise ApiError("local", f"{path.name} must be a JSON object")
    return value


def norm_url(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    return f"https://{parsed.hostname.lower()}{parsed.path.rstrip('/')}"


def strong_match(*values: Any, repositories: set[str] | None = None) -> bool:
    repositories = repositories or set()
    for value in values:
        if isinstance(value, dict):
            if strong_match(*value.values(), repositories=repositories):
                return True
        elif isinstance(value, list):
            if strong_match(*value, repositories=repositories):
                return True
        elif isinstance(value, str):
            if norm_url(value) and norm_url(value) in repositories:
                return True
            if any(term in value.casefold() for term in STRONG_TERMS):
                return True
    return False


def safe_papers_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "papers.ecosyste.ms" or parsed.username or parsed.password:
        return None
    return value


def extract_dois(value: Any) -> list[str]:
    found: list[str] = []
    def walk(item: Any) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                if key.casefold() in {"doi", "version_doi", "current_version_doi", "concept_doi"} and isinstance(child, str):
                    found.extend(DOI_RE.findall(child))
                elif isinstance(child, (dict, list)):
                    walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
    walk(value)
    return list(dict.fromkeys(item.lower().rstrip(".,);") for item in found))


def work_doi_map(works: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for work in works.get("works", []):
        if not isinstance(work, dict) or not isinstance(work.get("id"), str):
            continue
        for doi in extract_dois(work):
            result.setdefault(doi, work["id"])
        arxiv = work.get("arxiv")
        if isinstance(arxiv, dict) and isinstance(arxiv.get("id"), str):
            result.setdefault("10.48550/arxiv." + arxiv["id"].lower(), work["id"])
    return result


def repository_targets(works: dict[str, Any]) -> dict[str, str]:
    targets: dict[str, str] = {}
    for work in works.get("works", []):
        if isinstance(work, dict) and isinstance(work.get("id"), str):
            repo = work.get("repository")
            if isinstance(repo, str) and norm_url(repo):
                targets[norm_url(repo)] = work["id"]
    return targets


def api_items(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        for key in ("projects", "items", "mentions", "records"):
            if isinstance(value.get(key), list):
                return [item for item in value[key] if isinstance(item, dict)]
    return []


def text_values(value: Any) -> str:
    if isinstance(value, str):
        return value
    parts: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                candidate = item.get("value") or item.get("description") or item.get("text")
                if isinstance(candidate, str):
                    parts.append(candidate)
    elif isinstance(value, dict):
        parts.extend(item for item in value.values() if isinstance(item, str))
    return " ".join(parts)


def project_repository(project: dict[str, Any]) -> str:
    direct = project.get("repository_url")
    if isinstance(direct, str):
        return direct
    package = project.get("package")
    if isinstance(package, dict):
        repo = package.get("repository_url") or package.get("repository")
        if isinstance(repo, str):
            return repo
        metadata = package.get("repo_metadata")
        if isinstance(metadata, dict):
            full_name, host = metadata.get("full_name"), metadata.get("host")
            if isinstance(full_name, str) and isinstance(host, dict) and host.get("name"):
                return f"https://{host['name']}/{full_name}"
    return ""


def project_summary(project: dict[str, Any], source: str, target_repositories: set[str]) -> dict[str, Any] | None:
    name = project.get("name")
    repo = project_repository(project)
    description = text_values(project.get("descriptions")) or project.get("description") or ""
    if not strong_match(name, repo, description, project.get("package"), repositories=target_repositories):
        return None
    return {
        "project_id": project.get("project_id") or project.get("id"),
        "name": name,
        "repository_url": repo or None,
        "ecosystem": project.get("ecosystem"),
        "science_score": project.get("science_score"),
        "rank": project.get("score"),
        "description_excerpt": " ".join(str(description).split())[:500],
        "source": source,
    }


def write_seed_checkpoint(
    path: Path,
    seed_scan: dict[str, Any],
    matched: dict[int | str, dict[str, Any]],
    seed_matches: dict[int | str, list[dict[str, Any]]],
) -> None:
    """Atomically persist progress and identity matches, never the raw seed catalogue."""
    checkpoint = {
        "checkpoint_version": SEED_CHECKPOINT_VERSION,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "seed_scan": dict(seed_scan),
        "identity_matched_projects": list(matched.values()),
        "matching_search_seeds": {
            str(project_id): evidence[:20]
            for project_id, evidence in seed_matches.items()
        },
        "policy": {
            "raw_catalogue_rows_retained": False,
            "only_identity_relevant_seed_matches_retained": True,
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(checkpoint, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def restore_seed_checkpoint(value: dict[str, Any]) -> tuple[int, int, dict[int | str, dict[str, Any]], dict[int | str, list[dict[str, Any]]]]:
    """Restore only the bounded identity-matched state from a prior checkpoint."""
    if value.get("checkpoint_version") != SEED_CHECKPOINT_VERSION:
        raise ApiError("local", "Unsupported or missing seed checkpoint version")
    previous = value.get("seed_scan")
    if not isinstance(previous, dict) or previous.get("catalog_exhausted") is True:
        raise ApiError("local", "Seed checkpoint is not resumable")
    next_page = previous.get("next_page")
    pages_completed = previous.get("pages_completed_total")
    records_seen = previous.get("records_seen_total")
    if not isinstance(next_page, int) or next_page < 1:
        raise ApiError("local", "Seed checkpoint has no valid next_page")
    if not isinstance(pages_completed, int) or pages_completed < 0:
        raise ApiError("local", "Seed checkpoint has no valid pages_completed_total")
    if not isinstance(records_seen, int) or records_seen < 0:
        raise ApiError("local", "Seed checkpoint has no valid records_seen_total")

    matched: dict[int | str, dict[str, Any]] = {}
    for item in value.get("identity_matched_projects", []):
        if not isinstance(item, dict) or item.get("project_id") is None:
            continue
        matched[item["project_id"]] = item

    seed_matches: dict[int | str, list[dict[str, Any]]] = {}
    raw_matches = value.get("matching_search_seeds", {})
    if isinstance(raw_matches, dict):
        for raw_project_id, evidence in raw_matches.items():
            project_id: int | str = (
                int(raw_project_id) if str(raw_project_id).isdigit() else str(raw_project_id)
            )
            if isinstance(evidence, list):
                seed_matches[project_id] = [
                    item for item in evidence if isinstance(item, dict)
                ][:20]
    return next_page, pages_completed, matched, seed_matches


def collect_science(
    client: ApiClient,
    config: dict[str, Any],
    works: dict[str, Any],
    repos: dict[str, str],
    all_seeds: bool,
    *,
    max_seed_pages: int = DEFAULT_MAX_SEED_PAGES,
    checkpoint_every: int = DEFAULT_CHECKPOINT_EVERY,
    checkpoint_path: Path | None = None,
    resume_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    repo_set = set(repos)
    matched: dict[int | str, dict[str, Any]] = {}
    seed_matches: dict[int | str, list[dict[str, Any]]] = {}
    errors: list[str] = []
    seed_start_page = 1
    pages_completed_before_run = 0
    records_seen_before_run = 0

    if not 1 <= max_seed_pages <= 5000:
        raise ApiError("local", "max_seed_pages must be between 1 and 5000")
    if checkpoint_every < 1:
        raise ApiError("local", "checkpoint_every must be at least 1")

    seed_scan: dict[str, Any] = {
        "enabled": all_seeds,
        "page_size": SEED_PAGE_SIZE,
        "max_pages_this_run": max_seed_pages if all_seeds else 0,
        "pages_requested_this_run": 0,
        "pages_completed_this_run": 0,
        "pages_completed_total": 0,
        "records_seen_this_run": 0,
        "records_seen_total": 0,
        "start_page": 1,
        "last_page": None,
        "next_page": None if not all_seeds else 1,
        "stop_reason": "not_requested" if not all_seeds else "not_started",
        "catalog_exhausted": None if not all_seeds else False,
        "limit_reached": False,
        "resumed": False,
        "checkpoint_file": str(checkpoint_path.name) if checkpoint_path else None,
    }

    if resume_state is not None:
        if not all_seeds:
            raise ApiError("local", "--resume-checkpoint requires --all-seeds")
        seed_start_page, pages_completed_before_run, matched, seed_matches = restore_seed_checkpoint(resume_state)
        previous_scan = resume_state["seed_scan"]
        records_seen_before_run = int(previous_scan["records_seen_total"])
        seed_scan.update({
            "start_page": seed_start_page,
            "next_page": seed_start_page,
            "pages_completed_total": pages_completed_before_run,
            "records_seen_total": records_seen_before_run,
            "resumed": True,
            "resumed_from_pages": pages_completed_before_run,
        })

    def checkpoint() -> None:
        if checkpoint_path is not None and all_seeds:
            write_seed_checkpoint(checkpoint_path, seed_scan, matched, seed_matches)

    def add(project: dict[str, Any], source: str) -> None:
        item = project_summary(project, source, repo_set)
        if item and item.get("project_id") is not None:
            current = matched.setdefault(item["project_id"], item)
            for key, value in item.items():
                if key in {"project_id", "source", "discovery_sources"} or value in (None, "", [], {}):
                    continue
                existing = current.get(key)
                if existing in (None, "", [], {}):
                    current[key] = value
            sources = current.setdefault("discovery_sources", [])
            if source not in sources:
                sources.append(source)

    for known in config["services"]["science"].get("project_ids", []):
        project_id = known.get("project_id")
        if not isinstance(project_id, int):
            continue
        try:
            context = client.get(f"projects/{project_id}/search_context")
            if isinstance(context, dict):
                add({"project_id": project_id, "repository_url": context.get("repository_url"),
                     "descriptions": context.get("descriptions")}, "configured_project_id")
                if project_id in matched:
                    matched[project_id]["target_work_id"] = known.get("target_work_id")
                    matched[project_id]["context"] = {
                        "updated_at": context.get("updated_at"),
                        "last_synced_at": context.get("last_synced_at"),
                        "dependencies_indexed_at": context.get("dependencies_indexed_at"),
                        "languages": context.get("languages", [])[:10] if isinstance(context.get("languages"), list) else [],
                        "package_count": len(context.get("packages", [])) if isinstance(context.get("packages"), list) else None,
                        "direct_dependency_count": len(context.get("direct_dependencies", [])) if isinstance(context.get("direct_dependencies"), list) else None,
                    }
                    for endpoint, key in ((f"projects/{project_id}/external_identifiers", "external_identifiers"),
                                          (f"projects/{project_id}/swhids", "software_heritage")):
                        try:
                            extra = client.get(endpoint, {"page": 1, "per_page": 50} if key == "external_identifiers" else None)
                            if extra is not None:
                                matched[project_id][key] = extra[:50] if isinstance(extra, list) else extra
                        except ApiError as exc:
                            errors.append(f"Science {key}: {exc}")
            else:
                errors.append(f"Science project {project_id}: detail not found")
        except ApiError as exc:
            errors.append(f"Science project {project_id}: {exc}")

    for repository, work_id in list(repos.items())[:15]:
        try:
            result = client.get("software/lookup", {"q": repository, "kind": "repository_url", "limit": 25, "after_id": 0})
            for project in api_items(result):
                add(project, "software_lookup_repository")
                if project.get("project_id") in matched:
                    matched[project["project_id"]]["target_work_id"] = work_id
        except ApiError as exc:
            errors.append(f"Science repository lookup: {exc}")

    for doi, work_id in list(work_doi_map(works).items())[:20]:
        try:
            result = client.get("software/lookup", {"q": doi, "kind": "doi", "limit": 25, "after_id": 0})
            for project in api_items(result):
                add(project, "software_lookup_doi")
                if project.get("project_id") in matched:
                    item = matched[project["project_id"]]
                    item.setdefault("related_work_ids", [])
                    if work_id not in item["related_work_ids"]:
                        item["related_work_ids"].append(work_id)
        except ApiError as exc:
            errors.append(f"Science DOI lookup: {exc}")

    for term in ("DIO/ODI Reference Model", "dio-odi-reference-model",
                 "Digital Identity Optimization", "Ontology of Digital Identity",
                 "DIO/ODI MCP", "dio-odi-mcp"):
        try:
            result = client.get("software/search", {"q": term, "limit": 25, "after_id": 0})
            for project in api_items(result):
                add(project, "software_search_identity")
        except ApiError as exc:
            errors.append(f"Science software search: {exc}")

    if all_seeds:
        page = seed_start_page
        seed_scan["stop_reason"] = "page_budget_reached"
        while seed_scan["pages_requested_this_run"] < max_seed_pages:
            seed_scan["pages_requested_this_run"] += 1
            try:
                rows = client.get(
                    "projects/search_seeds",
                    {"page": page, "per_page": SEED_PAGE_SIZE},
                )
            except ApiError as exc:
                errors.append(f"Science search-seeds page {page}: {exc}")
                seed_scan["stop_reason"] = "request_error"
                seed_scan["next_page"] = page
                break

            seed_scan["pages_completed_this_run"] += 1
            seed_scan["pages_completed_total"] = (
                pages_completed_before_run + seed_scan["pages_completed_this_run"]
            )
            seed_scan["last_page"] = page

            if not isinstance(rows, list):
                errors.append(f"Science search-seeds page {page}: invalid response shape (expected an array)")
                seed_scan["stop_reason"] = "invalid_response"
                seed_scan["next_page"] = page
                break

            if not rows:
                seed_scan["stop_reason"] = "empty_page"
                seed_scan["catalog_exhausted"] = True
                seed_scan["next_page"] = None
                break

            seed_scan["records_seen_this_run"] += len(rows)
            seed_scan["records_seen_total"] = (
                records_seen_before_run + seed_scan["records_seen_this_run"]
            )

            for row in rows:
                if not isinstance(row, dict):
                    continue
                candidates = []
                for seed in row.get("seeds", []) if isinstance(row.get("seeds"), list) else []:
                    if isinstance(seed, dict) and strong_match(seed.get("value"), seed.get("normalized_value"), repositories=repo_set):
                        candidates.append(seed)
                for package in row.get("packages", []) if isinstance(row.get("packages"), list) else []:
                    if isinstance(package, dict):
                        for seed in package.get("seeds", []) if isinstance(package.get("seeds"), list) else []:
                            if isinstance(seed, dict) and strong_match(seed.get("value"), seed.get("normalized_value"), repositories=repo_set):
                                candidates.append(seed)
                if candidates and row.get("project_id") is not None:
                    seed_matches.setdefault(row["project_id"], []).extend(candidates[:20])
                    matched.setdefault(row["project_id"], {
                        "project_id": row["project_id"], "name": None,
                        "repository_url": row.get("repository_url"),
                        "science_score": row.get("science_score"),
                        "source": "search_seeds_identity_match",
                    })

            if len(rows) < SEED_PAGE_SIZE:
                seed_scan["stop_reason"] = "short_page"
                seed_scan["catalog_exhausted"] = True
                seed_scan["next_page"] = None
                break

            page += 1
            seed_scan["next_page"] = page
            if seed_scan["pages_completed_this_run"] % checkpoint_every == 0:
                checkpoint()
                print(
                    "Science Search Seeds checkpoint: "
                    f"pages={seed_scan['pages_completed_total']} "
                    f"records={seed_scan['records_seen_total']} "
                    f"next_page={seed_scan['next_page']} "
                    f"identity_projects={len(seed_matches)}",
                    flush=True,
                )
        else:
            seed_scan["stop_reason"] = "page_budget_reached"
            seed_scan["limit_reached"] = True
            seed_scan["catalog_exhausted"] = False

        if seed_scan["catalog_exhausted"] is None:
            seed_scan["catalog_exhausted"] = False
        checkpoint()
        print(
            "Science Search Seeds stopped: "
            f"reason={seed_scan['stop_reason']} "
            f"pages={seed_scan['pages_completed_total']} "
            f"records={seed_scan['records_seen_total']} "
            f"next_page={seed_scan['next_page']}",
            flush=True,
        )

    for project_id, item in list(matched.items()):
        if "context" not in item:
            try:
                context = client.get(f"projects/{project_id}/search_context")
                if isinstance(context, dict):
                    item["context"] = {
                        "updated_at": context.get("updated_at"),
                        "last_synced_at": context.get("last_synced_at"),
                        "dependencies_indexed_at": context.get("dependencies_indexed_at"),
                        "languages": context.get("languages", [])[:10] if isinstance(context.get("languages"), list) else [],
                        "package_count": len(context.get("packages", [])) if isinstance(context.get("packages"), list) else None,
                        "direct_dependency_count": len(context.get("direct_dependencies", [])) if isinstance(context.get("direct_dependencies"), list) else None,
                    }
            except ApiError as exc:
                errors.append(f"Science project context {project_id}: {exc}")
        for endpoint, key in (
            (f"projects/{project_id}/external_identifiers", "external_identifiers"),
            (f"projects/{project_id}/swhids", "software_heritage"),
        ):
            if key in item:
                continue
            try:
                extra = client.get(endpoint, {"page": 1, "per_page": 50} if key == "external_identifiers" else None)
                if extra is not None:
                    item[key] = extra[:50] if isinstance(extra, list) else extra
            except ApiError as exc:
                errors.append(f"Science {key} for project {project_id}: {exc}")

    for project_id, evidence in seed_matches.items():
        matched[project_id]["matching_search_seeds"] = evidence[:20]
        sources = matched[project_id].setdefault("discovery_sources", [])
        if "search_seeds_identity_match" not in sources:
            sources.append("search_seeds_identity_match")

    scan_complete = (
        not all_seeds or seed_scan.get("catalog_exhausted") is True
    )
    status = "complete" if not errors and scan_complete else "partial"
    return {
        "status": status,
        "request_count": client.requests,
        "not_found_count": client.not_found,
        "identity_matched_projects": sorted(matched.values(), key=lambda item: str(item.get("project_id"))),
        "full_seed_scan": all_seeds,
        "seed_projects_with_identity_matches": len(seed_matches),
        "seed_scan": seed_scan,
        "errors": errors,
    }


def api_get_absolute(client: ApiClient, url: str) -> Any:
    safe = safe_papers_url(url)
    if not safe:
        raise ApiError(client.service, "Rejected non-canonical Papers API URL")
    parsed = urlparse(safe)
    path = parsed.path.removeprefix("/api/v1/")
    return client.get(path, dict(parse_qsl(parsed.query)))


def collect_papers(client: ApiClient, works: dict[str, Any], repos: dict[str, str], max_papers: int) -> dict[str, Any]:
    doi_map = work_doi_map(works)
    repo_set = set(repos)
    errors: list[str] = []
    matching_papers: dict[str, dict[str, Any]] = {}
    matching_projects: dict[str, dict[str, Any]] = {}
    work_software: list[dict[str, Any]] = []

    for term in ("dio-odi-reference-model", "DIO/ODI Reference Model", "dio-odi-mcp"):
        try:
            for project in api_items(client.get("projects", {"q": term, "page": 1, "per_page": 25})):
                repo = project_repository(project)
                if strong_match(project.get("name"), repo, project.get("package"), repositories=repo_set):
                    key = str(project.get("project_url") or f"{project.get('ecosystem')}:{project.get('name')}")
                    matching_projects[key] = project
        except ApiError as exc:
            errors.append(f"Papers project search: {exc}")

    for project in matching_projects.values():
        mentions_url = safe_papers_url(project.get("mentions_url"))
        if not mentions_url:
            continue
        for page in range(1, 6):
            sep = "&" if urlparse(mentions_url).query else "?"
            try:
                rows = api_items(api_get_absolute(client, mentions_url + sep + urlencode({"page": page, "per_page": 50})))
            except ApiError as exc:
                errors.append(f"Papers project mentions: {exc}")
                break
            if not rows:
                break
            repo = project_repository(project)
            for mention in rows:
                paper_url = safe_papers_url(mention.get("paper_url"))
                if not paper_url:
                    continue
                try:
                    paper = api_get_absolute(client, paper_url)
                except ApiError as exc:
                    errors.append(f"Papers linked-paper detail: {exc}")
                    continue
                if isinstance(paper, dict):
                    doi = str(paper.get("doi") or "").lower()
                    if doi:
                        matching_papers[doi] = {
                            "doi": doi, "title": paper.get("title"),
                            "publication_date": paper.get("publication_date"),
                            "openalex_id": paper.get("openalex_id"),
                            "mentions_count": paper.get("mentions_count"),
                            "paper_url": paper.get("paper_url") or paper_url,
                            "source_project": project.get("name"),
                            "target_work_id": repos.get(norm_url(repo)),
                        }
            if len(rows) < 50:
                break

    for doi, work_id in list(doi_map.items())[:max_papers]:
        encoded = quote(doi, safe="")
        try:
            paper = client.get(f"papers/{encoded}")
            if paper is None:
                continue
            mentions = client.get(f"papers/{encoded}/mentions", {"page": 1, "per_page": 25})
            projects = []
            for mention in api_items(mentions)[:25]:
                project_url = safe_papers_url(mention.get("project_url"))
                if not project_url:
                    continue
                try:
                    project = api_get_absolute(client, project_url)
                except ApiError as exc:
                    errors.append(f"Papers linked-project detail: {exc}")
                    continue
                if isinstance(project, dict):
                    projects.append({
                        "ecosystem": project.get("ecosystem"),
                        "name": project.get("name"),
                        "project_url": project.get("project_url") or project_url,
                        "mentions_count": project.get("mentions_count"),
                    })
            work_software.append({
                "work_id": work_id, "doi": doi,
                "title": paper.get("title") if isinstance(paper, dict) else None,
                "publication_date": paper.get("publication_date") if isinstance(paper, dict) else None,
                "total_mentions": paper.get("mentions_count") if isinstance(paper, dict) else None,
                "software_projects_observed": projects,
                "software_project_count_observed": len(projects),
            })
        except ApiError as exc:
            errors.append(f"Papers canonical DOI lookup: {exc}")

    for doi, item in matching_papers.items():
        item["reference_status"] = "already_registered" if doi in doi_map else "review_required"
        item["related_work_id"] = doi_map.get(doi)

    return {
        "status": "complete" if not errors else "partial",
        "request_count": client.requests,
        "not_found_count": client.not_found,
        "matched_software_projects": [
            {"ecosystem": item.get("ecosystem"), "name": item.get("name"),
             "project_url": item.get("project_url"), "mentions_url": item.get("mentions_url"),
             "mentions_count": item.get("mentions_count")}
            for item in matching_projects.values()
        ],
        "papers_mentioning_dio_odi_software": sorted(matching_papers.values(), key=lambda item: item.get("doi") or ""),
        "canonical_work_software_context": work_software,
        "errors": errors,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Ecosyste.ms discovery report", "",
        f"Generated: {report['generated_at']}", "",
        "Read-only, review-only output. Only identity-relevant observations are retained.", "",
        "## Coverage", "",
        f"- Science API: **{report['science']['status']}** ({report['science']['request_count']} requests)",
        f"- Papers API: **{report['papers']['status']}** ({report['papers']['request_count']} requests)",
        f"- Full Science search-seed scan: **{'enabled' if report['science']['full_seed_scan'] else 'not run'}**", "",
    ]
    seed_scan = report["science"].get("seed_scan", {})
    if seed_scan.get("enabled"):
        lines.extend([
            f"- Seed-scan status: **{'catalog exhausted' if seed_scan.get('catalog_exhausted') else 'partial / checkpointed'}**",
            f"- Pages completed: **{seed_scan.get('pages_completed_total', 0)}** (this run: {seed_scan.get('pages_completed_this_run', 0)})",
            f"- Records seen: **{seed_scan.get('records_seen_total', 0)}**",
            f"- Stop reason: **{seed_scan.get('stop_reason', 'unknown')}**",
            f"- Next page: **{seed_scan.get('next_page') if seed_scan.get('next_page') is not None else 'none'}**",
            f"- Checkpoint: **{seed_scan.get('checkpoint_file') or 'not written'}**",
            "",
        ])
    lines.extend([
        "## Science identity matches", "",
    ])
    projects = report["science"]["identity_matched_projects"]
    if not projects:
        lines.append("No DIO/ODI identity-matched project was returned by this run.")
    for item in projects:
        lines.extend([
            f"### {item.get('name') or 'Science project ' + str(item.get('project_id'))}", "",
            f"- Project ID: {item.get('project_id')}",
            f"- Repository: {item.get('repository_url') or 'not supplied'}",
            f"- Science Score: {item.get('science_score') if item.get('science_score') is not None else 'not supplied'}",
            f"- Rank: {item.get('rank') if item.get('rank') is not None else 'not supplied'}",
            f"- Discovery sources: {', '.join(item.get('discovery_sources', []))}", "",
        ])
    lines.extend(["## Papers mentioning DIO/ODI software", ""])
    papers = report["papers"]["papers_mentioning_dio_odi_software"]
    if not papers:
        lines.append("No matching project-to-paper mention was returned by this run.")
    for paper in papers:
        lines.extend([
            f"### {paper.get('title') or paper.get('doi')}", "",
            f"- DOI: {paper.get('doi')}",
            f"- Publication date: {paper.get('publication_date') or 'not supplied'}",
            f"- Registry status: {paper.get('reference_status')}",
            f"- Source project: {paper.get('source_project')}", "",
        ])
    lines.extend(["## Software mentioned by canonical DIO/ODI papers", ""])
    if not report["papers"]["canonical_work_software_context"]:
        lines.append("No paper-to-software mention records were available for the canonical DOI set.")
    for work in report["papers"]["canonical_work_software_context"]:
        lines.extend([
            f"### {work.get('work_id')} — {work.get('title') or work.get('doi')}", "",
            f"- DOI: {work.get('doi')}",
            f"- Observed software projects: {work.get('software_project_count_observed')}",
        ])
        for project in work.get("software_projects_observed", [])[:10]:
            lines.append(f"  - {project.get('ecosystem')}: {project.get('name')} ({project.get('project_url')})")
        lines.append("")
    lines.extend([
        "## Data and interpretation", "",
        "Ecosyste.ms API data is licensed CC BY-SA 4.0. Further redistribution must retain attribution and compatible share-alike terms. Science Score and ranking are platform-generated metadata, not peer review or validation of DIO/ODI.", "",
        "A software package mentioned by a canonical DIO/ODI paper is research context, not evidence that its authors adopted DIO/ODI. A paper mentioning a DIO/ODI repository is a review candidate until its content and authorship are checked.", "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="ecosyste-ms-output")
    parser.add_argument("--all-seeds", action="store_true", help="Paginate the live Science Search Seeds catalogue and retain only strong DIO/ODI identity matches.")
    parser.add_argument("--max-seed-pages", type=int, default=DEFAULT_MAX_SEED_PAGES,
                        help="Maximum number of seed pages to request in this run (1-5000).")
    parser.add_argument("--checkpoint-every", type=int, default=DEFAULT_CHECKPOINT_EVERY,
                        help="Write a resumable checkpoint every N completed pages.")
    parser.add_argument("--resume-checkpoint", type=Path,
                        help="Resume a seed scan from a prior seed-scan-checkpoint.json file.")
    parser.add_argument("--max-canonical-papers", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.max_canonical_papers <= 30:
        parser.error("--max-canonical-papers must be between 1 and 30")
    if not 1 <= args.max_seed_pages <= 5000:
        parser.error("--max-seed-pages must be between 1 and 5000")
    if args.checkpoint_every < 1:
        parser.error("--checkpoint-every must be at least 1")
    if args.resume_checkpoint and not args.all_seeds:
        parser.error("--resume-checkpoint requires --all-seeds")

    config = read_json(CONFIG_PATH)
    works = read_json(ROOT / "metadata" / "works.json")
    repos = repository_targets(works)
    science_client = ApiClient("Science", config["services"]["science"]["api_base"])
    papers_client = ApiClient("Papers", config["services"]["papers"]["api_base"])

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        resume_state = (
            read_json(args.resume_checkpoint)
            if args.resume_checkpoint else None
        )
        science = collect_science(
            science_client, config, works, repos, args.all_seeds,
            max_seed_pages=args.max_seed_pages,
            checkpoint_every=args.checkpoint_every,
            checkpoint_path=output_dir / "seed-scan-checkpoint.json",
            resume_state=resume_state,
        )
    except ApiError as exc:
        science = {"status": "failed", "request_count": science_client.requests,
                   "not_found_count": science_client.not_found, "identity_matched_projects": [],
                   "full_seed_scan": args.all_seeds, "seed_projects_with_identity_matches": 0,
                   "seed_scan": {
                       "enabled": args.all_seeds, "stop_reason": "fatal_error",
                       "catalog_exhausted": False, "next_page": None,
                       "pages_completed_total": 0, "pages_completed_this_run": 0,
                       "records_seen_total": 0, "records_seen_this_run": 0,
                   },
                   "errors": [str(exc)]}
    try:
        papers = collect_papers(papers_client, works, repos, args.max_canonical_papers)
    except ApiError as exc:
        papers = {"status": "failed", "request_count": papers_client.requests,
                  "not_found_count": papers_client.not_found, "matched_software_projects": [],
                  "papers_mentioning_dio_odi_software": [], "canonical_work_software_context": [],
                  "errors": [str(exc)]}

    report = {
        "report_type": "ecosyste-ms-dio-odi-discovery", "report_version": "0.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "attribution": {"source": "Ecosyste.ms Science and Papers", "data_license": "CC-BY-SA-4.0",
                        "source_urls": ["https://science.ecosyste.ms/", "https://papers.ecosyste.ms/",
                                        "https://github.com/ecosyste-ms/science",
                                        "https://github.com/ecosyste-ms/science-mcp"]},
        "policy": {"read_only": True, "canonical_registry_writes": False, "scf_writes": False,
                   "raw_search_results_retained": False, "complete_seed_exports_retained": False,
                   "only_identity_relevant_observations_retained": True, "human_review_required": True},
        "science": science, "papers": papers,
    }

    (output_dir / "ecosyste-ms-candidates.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "ecosyste-ms-candidates.md").write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({
        "science_status": science["status"], "papers_status": papers["status"],
        "science_identity_matches": len(science["identity_matched_projects"]),
        "papers_mentioning_software": len(papers["papers_mentioning_dio_odi_software"]),
        "canonical_papers_with_software_mentions": len(papers["canonical_work_software_context"]),
        "full_seed_scan": args.all_seeds,
        "seed_scan": science.get("seed_scan", {}),
        "output_dir": str(output_dir),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
