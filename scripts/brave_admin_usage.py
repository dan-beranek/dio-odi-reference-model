"""Optional read-only monthly usage telemetry for Brave Search API.

The admin key is separate from search API keys and requires only usage:read.
The endpoint reports usage measures and billing basis, not monetary charges.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_URL = "https://api.search.brave.com/admin/v1/usage"
USER_AGENT = "DIO-ODI-SCF-Discovery/0.1 (+https://vocab.danielberanek.cz/)"
MAX_RESPONSE_BYTES = 4_000_000


class BraveAdminUsageError(RuntimeError):
    """Raised when the optional Brave usage report cannot be read safely."""


def fetch_monthly_usage(
    admin_key: str,
    *,
    now: datetime | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    """Fetch month-to-date aggregate usage, grouped by endpoint and billing plan."""
    if not isinstance(admin_key, str) or not admin_key.strip():
        raise BraveAdminUsageError("Brave Admin API key is missing")

    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    params = [
        ("starting_at", start.isoformat().replace("+00:00", "Z")),
        ("ending_at", now.isoformat().replace("+00:00", "Z")),
        ("bucket_width", "1d"),
        ("group_by", "endpoint"),
        ("group_by", "plan_id"),
        ("limit", "31"),
    ]
    request = Request(
        API_URL + "?" + urlencode(params),
        headers={
            "Authorization": f"Bearer {admin_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        raise BraveAdminUsageError(
            f"Brave Admin API returned HTTP {exc.code}"
        ) from None
    except (URLError, TimeoutError, OSError):
        raise BraveAdminUsageError("Brave Admin API request failed") from None

    if len(raw) > MAX_RESPONSE_BYTES:
        raise BraveAdminUsageError("Brave Admin API response exceeded the size limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BraveAdminUsageError("Brave Admin API returned invalid JSON") from None

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise BraveAdminUsageError("Brave Admin API returned a malformed usage report")

    metrics = ("requests", "queries", "input_tokens", "output_tokens")
    totals: dict[str, int | float | None] = {metric: None for metric in metrics}
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    bucket_count = 0

    for bucket in payload["data"]:
        if not isinstance(bucket, dict):
            continue
        bucket_count += 1
        for item in bucket.get("results", []):
            if not isinstance(item, dict):
                continue
            endpoint = str(item.get("endpoint") or "all")
            plan_id = str(item.get("plan_id") or "unknown")
            key = (endpoint, plan_id)
            group = groups.setdefault(key, {
                "endpoint": endpoint,
                "plan_id": plan_id,
                "requests": None,
                "queries": None,
                "input_tokens": None,
                "output_tokens": None,
            })
            for metric in metrics:
                value = item.get(metric)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    totals[metric] = (totals[metric] or 0) + value
                    group[metric] = (group[metric] or 0) + value

    plans = payload.get("plans", {})
    plan_details: dict[str, dict[str, Any]] = {}
    if isinstance(plans, dict):
        for plan_id, details in plans.items():
            if isinstance(details, dict):
                plan_details[str(plan_id)] = {
                    "name": details.get("name"),
                    "billing_model": details.get("billing_model"),
                    "billed_on": details.get("billed_on", []),
                }

    return {
        "period_start": start.date().isoformat(),
        "period_end": now.date().isoformat(),
        "bucket_width": "1d",
        "bucket_count": bucket_count,
        "usage_totals": totals,
        "by_endpoint_and_plan": [
            {
                **group,
                "plan": plan_details.get(group["plan_id"], {}),
            }
            for _, group in sorted(groups.items())
        ],
        "data_refreshed_at": payload.get("data_refreshed_at"),
        "has_more": bool(payload.get("has_more")),
        "scope_note": (
            "Month-to-date Brave usage is organization/account-wide and can include "
            "other API keys or integrations using the same organization."
        ),
        "billing_note": (
            "Brave Admin API reports usage measures and each plan's billed_on basis; "
            "it does not report monetary charges."
        ),
    }
