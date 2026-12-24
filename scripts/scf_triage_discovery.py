"""Deterministic triage rules for web-discovery observations."""
from __future__ import annotations
from typing import Any
from urllib.parse import urlsplit
from scripts.scf_triage_common import make_row, normalise_url, reception_match

def triage_discovery(item: dict[str, Any], index: dict[str, dict[str, Any]]) -> dict[str, Any]:
    ref = item.get("reference_status")
    cls = item.get("discovery_class")
    match = item.get("match_class")
    signals = set(item.get("matched_signals") or [])
    related = item.get("related_work_ids") or []
    reception = reception_match(item, index)

    if reception and reception.get("review_status") == "reviewed":
        record = {**item, "title": reception.get("title") or item.get("title"),
                  "source_url": reception.get("url") or item.get("source_url")}
        return make_row("discovery", record, "existing-reception-record-already-reviewed",
                        "none", "high", False,
                        "The exact source URL already has an External Reception record marked reviewed.",
                        "Do not reopen or duplicate the completed review. Reassess only if a new source delta is independently detected.",
                        external_reception_record_id=reception.get("id"),
                        external_reception_review_status="reviewed")

    if reception and reception.get("review_status") == "partially-reviewed" and reception.get("category") in {"ai-summary", "ai-explanation", "ai-presentation"}:
        record = {**item, "title": reception.get("title") or item.get("title"),
                  "source_url": reception.get("url") or item.get("source_url")}
        return make_row("discovery", record, "partial-supporting-representation-no-event",
                        "none", "high", False,
                        "The exact source URL already has a partially reviewed AI-generated supporting representation; it is not evidence of independent adoption by itself.",
                        "Keep the derivative nature explicit; do not create an SCF event from the summary or presentation alone.",
                        external_reception_record_id=reception.get("id"),
                        external_reception_review_status="partially-reviewed")

    if reception and reception.get("review_status") in {"link-only", "partially-reviewed"}:
        record = {**item, "title": reception.get("title") or item.get("title"),
                  "source_url": reception.get("url") or item.get("source_url")}
        return make_row("discovery", record, "existing-reception-record-needs-completion",
                        "medium" if reception.get("review_status") == "partially-reviewed" else "high",
                        "high", True,
                        f"This URL already has an External Reception record marked {reception.get('review_status')!r}.",
                        "Complete or explicitly close the existing record review; do not create a duplicate record.",
                        external_reception_record_id=reception.get("id"),
                        external_reception_review_status=reception.get("review_status"))

    url = normalise_url(item.get("source_url"))
    host = urlsplit(url).hostname or ""
    if host in {"archive.ph", "archive.is", "archive.li", "archive.today"}:
        return make_row("discovery", item, "intermediary-or-generic-index-no-scf-action", "none", "high", False,
                        "An archive intermediary is not itself an independent reception or registry record.",
                        "Do not create an SCF or External Reception record from the archive URL; use the original publisher page if identified.")
    if ref == "already-cited":
        return make_row("discovery", item, "already-covered-by-scf", "none", "high", False,
                        "The source URL or canonical identifier is already cited by an SCF event.",
                        "Preserve the existing citation; inspect only if a material source update is detected.")
    if ref == "already-registered":
        return make_row("discovery", item, "already-in-canonical-inventory", "none", "high", False,
                        "The source URL or identifier is already represented in a canonical DIO/ODI registry.",
                        "Do not create a duplicate reception or SCF record.")
    if cls == "author-corpus":
        return make_row("discovery", item, "author-corpus-or-distribution-trace", "none",
                        str(item.get("classification_confidence") or "medium"), False,
                        "The intake classifies this as author-authored, author-maintained, or a registered-work distribution trace.",
                        "Do not create an external-reception event. Update distribution inventory only if a canonical item is genuinely missing.",
                        discovery_subclass=item.get("discovery_subclass"))
    if cls == "independent-external-reception":
        return make_row("discovery", item, "human-review-independent-reception", "high",
                        str(item.get("classification_confidence") or "medium"), True,
                        "Structured metadata indicates an externally authored work; authorship and the actual DIO/ODI relationship need primary-source verification.",
                        "Inspect the primary record and decide whether it documents an independent citation, reuse, or interoperability artifact.",
                        discovery_subclass=item.get("discovery_subclass"))
    if cls == "external-registry-or-application":
        direct = {"core-identity-phrase", "distinctive-identity-phrase", "known-doi-reference", "known-arxiv-reference"}
        if match in {"unmatched-review-lead", "weak-identity-signal"} and not signals.intersection(direct):
            return make_row("discovery", item, "low-relevance-or-acronym-collision", "none", "medium", False,
                            "A registry/application heuristic fired without a direct identity or canonical-work signal.",
                            "Keep only as a suppressed discovery trace; do not add it to External Reception or SCF.")
        return make_row("discovery", item, "human-review-registry-or-application",
                        "high" if "registry" in str(item.get("discovery_subclass", "")) else "medium",
                        str(item.get("classification_confidence") or "medium"), True,
                        "A third-party registry or application relationship is plausible but not verified.",
                        "Verify the direct record, publisher, active status, canonical identifier, and independence before curating it.",
                        discovery_subclass=item.get("discovery_subclass"))

    if match in {"unmatched-review-lead", "weak-identity-signal"}:
        return make_row("discovery", item, "low-relevance-no-scf-action", "none",
                        "high" if match == "unmatched-review-lead" else "medium", False,
                        "No sufficiently specific DIO/ODI or canonical-work relationship signal is present.",
                        "Suppress from the SCF review queue but retain the discovery trace for auditability.")
    if match == "known-work-or-identifier" and related and signals.intersection({"exact-known-work-title", "similar-known-work-title"}):
        return make_row("discovery", item, "known-work-index-or-copy", "none", "medium", False,
                        "The page resolves to a known DIO/ODI work but does not establish a new independent citation.",
                        "Do not create an SCF event; consider a distribution/indexing record only for a distinct verified representation.",
                        related_work_ids=related)
    if match == "targeted-mcp-directory-result":
        search_page = ("?query=" in url or "?q=" in url or "/servers?" in url or "/connectors?" in url
                       or "source page unavailable" in str(item.get("title", "")).casefold())
        if search_page:
            return make_row("discovery", item, "directory-search-page-not-record", "none", "high", False,
                            "This is a directory search/results page, not a directly addressable server record.",
                            "Do not add it as a listing; reconsider only if a direct record URL is found.")
        return make_row("discovery", item, "human-review-mcp-directory-listing", "medium", "medium", True,
                        "A targeted MCP-directory result may be a listing, but a discovery hit does not prove a verified record or independent adoption.",
                        "Verify the direct server record, endpoint, namespace ID, displayed version, and upstream-registry provenance.")
    if match == "known-work-reference":
        if any(part in url for part in ("/search?", "?searchtype=", "?query=", "?q=")):
            return make_row("discovery", item, "search-index-page-not-citation", "none", "high", False,
                            "The URL is a search/results page, not the primary work that would establish a citation.",
                            "Do not count the search page as citation or SCF evidence; reconsider if a specific citing work is identified.")
        return make_row("discovery", item, "human-review-citation-or-reference", "high", "medium", True,
                        "The page appears to refer to a canonical DIO/ODI work, but independent citation and context are not established.",
                        "Inspect the primary page and reference list; confirm author, exact identifier, and citation context.")
    if match == "canonical-reference-url-result":
        title = str(item.get("title") or "").casefold()
        if any(host in url for host in ("archive.li", "archive.ph", "archive.is", "tavily.com/knowledge/")) or title in {"archive.li", "archive.ph", "archive.is", "arxiv"}:
            return make_row("discovery", item, "intermediary-or-generic-index-no-scf-action", "none", "medium", False,
                            "This is an archive intermediary or generic index, not primary evidence of independent reception.",
                            "Follow through to an identifiable primary record; do not create an event from this locator.")
        if ("arxiv.org/abs/" in url and not related and not signals.intersection(
                {"known-arxiv-reference", "known-doi-reference", "core-identity-phrase", "distinctive-identity-phrase", "exact-known-work-title", "similar-known-work-title"})):
            return make_row("discovery", item, "unrelated-arxiv-record-no-scf-action", "none", "high", False,
                            "The arXiv identifier does not map to a canonical DIO/ODI work and the fetched record contains no DIO/ODI or known-work signal.",
                            "Do not treat an unrelated record found by a broad reference query as external reception.")
        return make_row("discovery", item, "human-review-reference-url-lead", "low", "low", True,
                        "A canonical-reference query found this page, but the direct relationship and source role are not established.",
                        "Verify the page itself and decide whether it is an external representation, citation, or generic link surface.")
    if match == "identity-linked-identity":
        return make_row("discovery", item, "human-review-identity-linked-lead", "low", "low", True,
                        "The page contains distinctive DIO/ODI language, but authorship, independence, or substantive uptake is not established.",
                        "Check page ownership and substantive third-party reference; do not infer adoption from a name or phrase match.")
    return make_row("discovery", item, "human-review-unresolved", "low", "low", True,
                    "The candidate remains unresolved after deterministic identity, authorship, and duplicate checks.",
                    "Review the primary source before adding anything to External Reception or SCF.")
