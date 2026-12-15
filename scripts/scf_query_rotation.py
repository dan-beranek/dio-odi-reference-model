"""Provider-isolated persistent query rotation for SCF discovery."""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any

STATE_VERSION = 1
GROUP_INTERVAL_DAYS = {
    "identity": 1, "author-identifier": 1, "concept-anchor": 7,
    "known-work-title": 7, "external-relationship": 7,
    "mcp-directory-discovery": 7, "reference-url-discovery": 1,
    "bing-target-pages": 7,
    "work-identifier": 2,
}
BATCH_SIZE = {"reference-url-discovery": 5, "work-identifier": 8}


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "providers": {}}


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _provider_state(state: dict[str, Any], provider: str) -> dict[str, Any]:
    return state.setdefault("providers", {}).setdefault(
        provider, {"groups": {}, "seen_query_ids": []}
    )


def select_due_queries(queries, state, provider, *, now=None, force_full_sweep=False):
    """Select due queries independently for one provider, preserving inventory order."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    pstate = _provider_state(state, provider)
    known = set(pstate.get("known_query_ids", []))
    initialized = bool(pstate.get("inventory_initialized"))
    grouped = {}
    for query in queries:
        grouped.setdefault(query["group"], []).append(query)
    selected = []
    for group, items in grouped.items():
        if force_full_sweep:
            selected.extend(items)
            continue
        fresh = [item for item in items if item["id"] not in known] if initialized else []
        if fresh:
            selected.extend(fresh)
            continue
        gstate = pstate.get("groups", {}).get(group, {})
        last = _parse_time(gstate.get("last_successful_run"))
        due = force_full_sweep or last is None or now >= last + timedelta(
            days=GROUP_INTERVAL_DAYS.get(group, 7)
        )
        if not due:
            continue
        if group in BATCH_SIZE and not force_full_sweep:
            size = len(items)
            cursor = int(gstate.get("cursor", 0)) % max(1, size)
            count = min(BATCH_SIZE[group], size)
            selected.extend(items[(cursor + offset) % size] for offset in range(count))
        else:
            selected.extend(items)
    return selected


def full_sweep_due(state, provider, *, now=None, interval_days=21):
    """Check whether this provider is due for a periodic full inventory pass."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    pstate = _provider_state(state, provider)
    if not pstate.get("inventory_initialized"):
        return False
    last = _parse_time(pstate.get("last_full_sweep"))
    return last is None or now >= last + timedelta(days=interval_days)


def record_provider_result(state, provider, attempted_queries, *, success, now=None, inventory_queries=None, full_sweep=False):
    """Advance only successful provider batches; failures leave all cursors unchanged."""
    updated = deepcopy(state)
    if not success:
        return updated
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    pstate = _provider_state(updated, provider)
    was_initialized = bool(pstate.get("inventory_initialized"))
    grouped = {}
    for query in attempted_queries:
        grouped.setdefault(query["group"], []).append(query)
    seen = set(pstate.get("seen_query_ids", []))
    for group, batch in grouped.items():
        gstate = pstate.setdefault("groups", {}).setdefault(group, {})
        gstate["last_successful_run"] = now.isoformat().replace("+00:00", "Z")
        size = int(gstate.get("inventory_size", len(batch)))
        if group in BATCH_SIZE and size:
            gstate["cursor"] = (int(gstate.get("cursor", 0)) + len(batch)) % size
        seen.update(item["id"] for item in batch)
    pstate["seen_query_ids"] = sorted(seen)
    if inventory_queries is not None:
        pstate["known_query_ids"] = sorted({item["id"] for item in inventory_queries})
        pstate["inventory_initialized"] = True
        if not was_initialized:
            pstate["last_full_sweep"] = now.isoformat().replace("+00:00", "Z")
    if full_sweep:
        pstate["last_full_sweep"] = now.isoformat().replace("+00:00", "Z")
    return updated


def set_inventory_sizes(state, provider, queries):
    updated = deepcopy(state)
    pstate = _provider_state(updated, provider)
    counts = {}
    for query in queries:
        counts[query["group"]] = counts.get(query["group"], 0) + 1
    for group, count in counts.items():
        pstate.setdefault("groups", {}).setdefault(group, {})["inventory_size"] = count
    return updated
