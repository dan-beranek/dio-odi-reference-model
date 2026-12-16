#!/usr/bin/env python3
"""Run bounded, manual Brave Answers research without changing canonical DIO/ODI data."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_URL = "https://api.search.brave.com/res/v1/chat/completions"
USER_AGENT = "DIO-ODI-Brave-Answers-Research/0.1 (+https://vocab.danielberanek.cz/)"
MAX_RESPONSE_BYTES = 12_000_000
MAX_QUESTIONS = 5
MAX_QUESTION_LENGTH = 8_000
MIN_REQUEST_INTERVAL_SECONDS = 0.6
MAX_RATE_LIMIT_RETRIES = 3


class BraveAnswersError(RuntimeError):
    """Raised when an Answers request cannot be completed safely."""


def parse_questions(value: str) -> list[str]:
    """Treat each non-empty input line as one standalone question."""
    if not isinstance(value, str):
        raise BraveAnswersError("Questions input must be text")
    questions = [line.strip() for line in value.splitlines() if line.strip()]
    if not questions:
        raise BraveAnswersError("At least one non-empty question is required")
    if len(questions) > MAX_QUESTIONS:
        raise BraveAnswersError(f"At most {MAX_QUESTIONS} questions are allowed per run")
    if any(len(question) > MAX_QUESTION_LENGTH for question in questions):
        raise BraveAnswersError(f"Each question must be at most {MAX_QUESTION_LENGTH} characters")
    return questions


def tagged_json_values(value: str, tag: str) -> list[dict[str, Any]]:
    pattern = re.compile(rf"<{tag}>\s*(\{{.*?\}})\s*</{tag}>", re.DOTALL)
    values: list[dict[str, Any]] = []
    for match in pattern.finditer(value):
        try:
            item = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            values.append(item)
    return values


def numeric_header(value: str | None) -> int | float | None:
    if not value:
        return None
    try:
        number = float(value.strip())
    except ValueError:
        return None
    return int(number) if number.is_integer() else number


def usage_headers(response: Any) -> dict[str, int | float]:
    names = (
        "X-Request-Requests", "X-Request-Queries", "X-Request-Tokens-In",
        "X-Request-Tokens-Out", "X-Request-Requests-Cost", "X-Request-Queries-Cost",
        "X-Request-Tokens-In-Cost", "X-Request-Tokens-Out-Cost", "X-Request-Total-Cost",
    )
    result: dict[str, int | float] = {}
    for name in names:
        headers = getattr(response, "headers", None)
        value = headers.get(name) if headers is not None else None
        if value is None and hasattr(response, "getheader"):
            value = response.getheader(name)
        parsed = numeric_header(value)
        if parsed is not None:
            result[name] = parsed
    return result


def error_code(error: HTTPError) -> str | None:
    try:
        payload = json.loads(error.read(MAX_RESPONSE_BYTES).decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    details = payload.get("error") if isinstance(payload, dict) else None
    code = details.get("code") if isinstance(details, dict) else None
    return code if isinstance(code, str) else None


def rate_limit_reset(error: HTTPError) -> float:
    raw = error.headers.get("X-RateLimit-Reset") if error.headers else None
    if raw:
        try:
            return max(1.0, float(raw.split(",", 1)[0].strip()))
        except ValueError:
            pass
    return 1.0


def read_stream(response: Any) -> str:
    pieces: list[str] = []
    total_bytes = 0
    for raw_line in response:
        total_bytes += len(raw_line)
        if total_bytes > MAX_RESPONSE_BYTES:
            raise BraveAnswersError("Brave Answers stream exceeded the response-size limit")
        try:
            line = raw_line.decode("utf-8").strip()
        except UnicodeDecodeError:
            raise BraveAnswersError("Brave Answers returned a non-UTF-8 stream") from None
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        if not data:
            continue
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            continue
        choices = chunk.get("choices") if isinstance(chunk, dict) else None
        if not isinstance(choices, list):
            continue
        for choice in choices:
            delta = choice.get("delta") if isinstance(choice, dict) else None
            content = delta.get("content") if isinstance(delta, dict) else None
            if isinstance(content, str):
                pieces.append(content)
    return "".join(pieces)


def parse_stream(stream_text: str) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    raw_citations = tagged_json_values(stream_text, "citation")
    usage_values = tagged_json_values(stream_text, "usage")
    answer = re.sub(
        r"<(?:citation|usage|progress)>\s*.*?\s*</(?:citation|usage|progress)>",
        " ",
        stream_text,
        flags=re.DOTALL,
    )
    answer = re.sub(r"[ \t]+\n", "\n", answer)
    answer = re.sub(r"\n{3,}", "\n\n", answer).strip()

    citations: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in raw_citations:
        url = item.get("url")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        citations.append({
            "number": item.get("number"),
            "url": url,
            "snippet": item.get("snippet") if isinstance(item.get("snippet"), str) else "",
            "favicon": item.get("favicon") if isinstance(item.get("favicon"), str) else "",
            "start_index": item.get("start_index"),
            "end_index": item.get("end_index"),
        })
    usage = usage_values[-1] if usage_values else {}
    return answer, citations, usage


def request_answer(
    question: str,
    api_key: str,
    *,
    country: str = "CZ",
    timeout: int = 180,
    opener: Callable[..., Any] = urlopen,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    last_request_at: float | None = None,
) -> tuple[dict[str, Any], float]:
    if not isinstance(api_key, str) or not api_key.strip():
        raise BraveAnswersError("BRAVE_ANSWERS_API_KEY is missing")
    if not isinstance(question, str) or not question.strip():
        raise BraveAnswersError("Question must be non-empty")
    country = country.strip().upper()
    if country != "ALL" and not re.fullmatch(r"[A-Z]{2}", country):
        raise BraveAnswersError("Country must be a two-letter ISO country code or ALL")

    now = clock()
    if last_request_at is not None:
        wait = MIN_REQUEST_INTERVAL_SECONDS - (now - last_request_at)
        if wait > 0:
            sleeper(wait)
            now = clock()
    request_at = now

    payload = {
        "model": "brave",
        "stream": True,
        "enable_citations": True,
        "enable_research": False,
        "country": country,
        "safesearch": "moderate",
        "messages": [{"role": "user", "content": question.strip()}],
    }
    request = Request(
        API_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "X-Subscription-Token": api_key,
            "Accept": "text/event-stream",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )

    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            with opener(request, timeout=timeout) as response:
                stream_text = read_stream(response)
                header_usage = usage_headers(response)
            answer, citations, stream_usage = parse_stream(stream_text)
            if not answer:
                raise BraveAnswersError("Brave Answers returned an empty answer")
            return {
                "question": question.strip(),
                "answer": answer,
                "citations": citations,
                "usage": {"stream": stream_usage, "response_headers": header_usage},
            }, request_at
        except HTTPError as exc:
            code = error_code(exc)
            if code == "RATE_LIMITED" and attempt < MAX_RATE_LIMIT_RETRIES:
                sleeper(rate_limit_reset(exc) * (2 ** attempt))
                request_at = clock()
                continue
            if code == "QUOTA_LIMITED":
                raise BraveAnswersError("Brave Answers monthly request quota has been exhausted") from None
            if code in {"CREDIT_EXHAUSTED", "USAGE_LIMIT_EXCEEDED"}:
                raise BraveAnswersError("Brave Answers spending or credit limit has been reached") from None
            raise BraveAnswersError(f"Brave Answers returned HTTP {exc.code} ({code or 'unknown error'})") from None
        except (URLError, TimeoutError, OSError):
            raise BraveAnswersError("Brave Answers request failed") from None

    raise BraveAnswersError("Brave Answers rate-limit retries were exhausted")


def run_answers(
    questions: list[str],
    api_key: str,
    *,
    country: str = "CZ",
    opener: Callable[..., Any] = urlopen,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    if not isinstance(questions, list) or not 1 <= len(questions) <= MAX_QUESTIONS:
        raise BraveAnswersError(f"Provide between 1 and {MAX_QUESTIONS} questions")
    results: list[dict[str, Any]] = []
    last_request_at: float | None = None
    for question in questions:
        result, last_request_at = request_answer(
            question, api_key, country=country, opener=opener,
            sleeper=sleeper, clock=clock, last_request_at=last_request_at,
        )
        results.append(result)
    return {
        "report_type": "brave-answers-manual-research",
        "report_version": "0.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provider": "Brave Answers",
        "country": country.upper(),
        "request_count": len(results),
        "research_mode": False,
        "citations_enabled": True,
        "rate_limit_policy": {
            "plan_limit_requests_per_second": 2,
            "minimum_request_interval_seconds": MIN_REQUEST_INTERVAL_SECONDS,
            "execution": "sequential",
        },
        "policy": {
            "manual_dispatch_only": True,
            "maximum_questions_per_run": MAX_QUESTIONS,
            "provider_answer_is_research_assistance_not_primary_evidence": True,
            "citations_are_references_to_check_not_verified_support": True,
            "automatic_registry_or_scf_writes": False,
            "human_review_required": True,
        },
        "results": results,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Brave Answers — manual research", "",
        f"Generated: {report['generated_at']}",
        f"Country: {report['country']}",
        f"Requests: **{report['request_count']}**",
        "Mode: single-search; research mode disabled; citations enabled.", "",
        "> AI-generated answers are research leads, not primary evidence. Open and inspect cited source pages before recording any claim or external reception. This report does not update SCF or canonical registries.", "",
    ]
    for index, result in enumerate(report["results"], start=1):
        lines.extend([
            f"## Question {index}", "",
            f"**Question:** {result['question']}", "",
            result["answer"], "", "### Sources", "",
        ])
        if result["citations"]:
            for citation in result["citations"]:
                number = citation.get("number") or "—"
                snippet = f" — {citation['snippet']}" if citation.get("snippet") else ""
                lines.append(f"{number}. [{citation['url']}]({citation['url']}){snippet}")
        else:
            lines.append("No structured citation objects were returned.")
        usage = result.get("usage", {})
        stream_usage = usage.get("stream", {}) if isinstance(usage, dict) else {}
        header_usage = usage.get("response_headers", {}) if isinstance(usage, dict) else {}
        if stream_usage or header_usage:
            lines.extend(["", "### Usage telemetry", ""])
            if stream_usage:
                lines.append(f"- Stream usage: {json.dumps(stream_usage, ensure_ascii=False, sort_keys=True)}")
            if header_usage:
                lines.append(f"- Response usage headers: {json.dumps(header_usage, ensure_ascii=False, sort_keys=True)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("brave-answers-output"))
    parser.add_argument("--country", default=os.environ.get("ANSWERS_COUNTRY", "CZ"))
    args = parser.parse_args()
    try:
        questions = parse_questions(os.environ.get("ANSWERS_QUESTIONS", ""))
        report = run_answers(
            questions, os.environ.get("BRAVE_ANSWERS_API_KEY", ""),
            country=args.country,
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "brave-answers-research.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (args.output_dir / "brave-answers-research.md").write_text(
            render_markdown(report), encoding="utf-8"
        )
    except (BraveAnswersError, OSError, ValueError) as exc:
        print(f"Brave Answers research failed: {exc}", file=sys.stderr)
        return 1
    citations = sum(len(item["citations"]) for item in report["results"])
    print(f"Brave Answers complete: {report['request_count']} requests, {citations} citation records.")
    print(f"Output directory: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
