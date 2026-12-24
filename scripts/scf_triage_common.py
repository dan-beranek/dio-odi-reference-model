"""Shared helpers for deterministic SCF candidate triage."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

def load_json(path: str | Path | None, *, required: bool = False) -> dict[str, Any]:
    if not path:
        if required:
            raise ValueError("A required JSON input path was not supplied")
        return {}
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def normalise_url(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        p = urlsplit(value.strip())
        if p.scheme.casefold() not in {"http", "https"} or not p.hostname:
            return ""
        host = p.hostname.casefold().removeprefix("www.")
        port = p.port
    except ValueError:
        return ""
    netloc = host
    if port and not ((p.scheme.casefold() == "https" and port == 443) or
                     (p.scheme.casefold() == "http" and port == 80)):
        netloc = f"{host}:{port}"
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if k.casefold() not in {"fbclid", "gclid", "ref", "source"}
             and not k.casefold().startswith("utm_")]
    return urlunsplit((p.scheme.casefold(), netloc, p.path.rstrip("/") or "/",
                       urlencode(query, doseq=True), ""))


def changed_paths(before: Any, after: Any, prefix: str = "") -> list[str]:
    if isinstance(before, dict) and isinstance(after, dict):
        out: list[str] = []
        for key in sorted(set(before) | set(after)):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in before or key not in after:
                out.append(path)
            else:
                out.extend(changed_paths(before[key], after[key], path))
        return out
    return [prefix or "__value__"] if before != after else []


def reception_index(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for item in registry.get("entries", []):
        if isinstance(item, dict) and (url := normalise_url(item.get("url"))):
            out[url] = item
    return out


def reception_match(item: dict[str, Any], index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Find a canonical External Reception record regardless of its review status."""
    urls = [item.get("source_url"), *(item.get("source_urls") or []), *(item.get("evidence_urls") or [])]
    for url in urls:
        match = index.get(normalise_url(url))
        if match:
            return match
    return None


def pending_reception_match(item: dict[str, Any], index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    match = reception_match(item, index)
    return match if match and match.get("review_status") in {"link-only", "partially-reviewed"} else None


def make_row(source: str, item: dict[str, Any], disposition: str, priority: str,
             confidence: str, human: bool, reason: str, action: str, **extra: Any) -> dict[str, Any]:
    title = (item.get("title") or item.get("release_name") or item.get("workflow_name")
             or (f"{item['registry']} record update" if item.get("registry")
                 else item.get("source_record_id") or "Untitled observation"))
    url = item.get("source_url") or item.get("url") or item.get("record_url")
    row = {
        "source": source, "kind": item.get("kind"),
        "candidate_id": str(item.get("candidate_id") or item.get("candidate_key") or item.get("id") or ""),
        "candidate_fingerprint": item.get("candidate_fingerprint") or item.get("change_fingerprint"),
        "title": str(title), "source_url": url if isinstance(url, str) else None,
        "date_candidate": item.get("date_candidate") or item.get("published_date") or item.get("published_at"),
        "existing_event_ids": sorted(set(item.get("existing_event_ids") or [])),
        "reference_status": item.get("reference_status"),
        "triage_disposition": disposition, "priority": priority, "confidence": confidence,
        "requires_human_review": human, "reason": reason, "recommended_action": action,
    }
    row.update(extra)
    return row
