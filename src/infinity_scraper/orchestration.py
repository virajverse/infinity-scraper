"""Coordinate Infinity engines with an optional local Spectra Chrome bridge."""

from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from infinity_scraper.config import (
    DEFAULT_SPECTRA_BASE_URL,
    ORCHESTRATION_BROWSER_WAIT_SECONDS,
    ORCHESTRATION_CONNECT_TIMEOUT_SECONDS,
    ORCHESTRATION_MAX_DOCUMENT_ROWS,
    ORCHESTRATION_MIN_CONTENT_CHARS,
)
from infinity_scraper.contracts import (
    AttemptRecord,
    EngineName,
    ExtractionFailure,
    ExtractionTask,
    UnifiedExtractionResult,
)
from infinity_scraper.engines.browser import fetch_url_browser
from infinity_scraper.engines.fast import fetch_url_fast
from infinity_scraper.extractors.office import extract_docx_from_url, extract_xlsx_from_url
from infinity_scraper.extractors.pdf import extract_pdf_from_url


def _needs_browser_escalation(result: Any) -> Optional[str]:
    text = f"{result.title}\n{result.content_text}\n{result.content_markdown}\n{result.raw_html[:4000]}".lower()
    if result.status_code in (401, 403, 408, 425, 429) or result.status_code >= 500:
        return f"http_{result.status_code}"
    login_wall_markers = (
        "sign in to continue", "log in to continue", "please log in",
        "login required", "authentication required", "sign in to view",
        "you must be logged in", "you need to sign in",
    )
    if any(marker in text for marker in login_wall_markers):
        return "login_required"
    challenge_markers = (
        "just a moment", "cf-turnstile", "prove your humanity", "access denied",
        "checking your browser", "captcha", "enable javascript to run this app",
    )
    if result.metadata.get("is_bot_challenge") or any(marker in text for marker in challenge_markers):
        return "challenge_or_javascript_wall"
    if len((result.content_text or "").strip()) < ORCHESTRATION_MIN_CONTENT_CHARS:
        return "thin_content"
    return None


def _extract_requested_fields(result: UnifiedExtractionResult, raw_html: str, fields: Dict[str, str]) -> None:
    """Extract caller-supplied CSS fields and attach explicit coverage to the shared result."""
    if not fields:
        return
    result.requested_fields = list(fields)
    soup = BeautifulSoup(raw_html or "", "lxml")
    extracted: Dict[str, Any] = {}
    missing: List[str] = []
    for name, selector in fields.items():
        value = None
        try:
            element = soup.select_one(selector)
            if element is not None:
                for attribute in ("value", "content", "href", "src"):
                    candidate = str(element.get(attribute) or "").strip()
                    if candidate:
                        value = candidate
                        break
                if not value:
                    value = element.get_text(" ", strip=True)
        except Exception:
            value = None
        if not value:
            extracted[name] = None
            missing.append(name)
        else:
            extracted[name] = value
    result.extracted_fields = extracted
    result.missing_fields = missing
    if missing:
        result.partial = True
        result.failure = ExtractionFailure(
            category="fields_missing",
            message=f"Could not extract requested fields: {', '.join(missing)}",
            retryable=True,
        )


def _merge_extraction_results(
    first: UnifiedExtractionResult,
    second: UnifiedExtractionResult,
    requested_fields: Dict[str, str],
) -> UnifiedExtractionResult:
    """Choose the stronger source result and fill any requested fields from either engine."""
    def rank(result: UnifiedExtractionResult):
        values = [result.extracted_fields.get(name) for name in requested_fields]
        matched = sum(value is not None and (not isinstance(value, str) or bool(value.strip())) for value in values)
        return matched, bool(result.content), len(result.content), bool(result.title), not result.partial

    winner, other = (first, second) if rank(first) >= rank(second) else (second, first)
    merged = winner.model_copy(deep=True)
    combined = dict(other.extracted_fields)
    combined.update({key: value for key, value in winner.extracted_fields.items() if value is not None and (not isinstance(value, str) or value.strip())})
    if requested_fields:
        merged.requested_fields = list(requested_fields)
        merged.extracted_fields = {name: combined.get(name) for name in requested_fields}
        merged.missing_fields = [name for name, value in merged.extracted_fields.items() if value is None or (isinstance(value, str) and not value.strip())]
    merged.attempts = first.attempts + [item for item in second.attempts if item not in first.attempts]
    if len(other.content) > len(merged.content):
        merged.content = other.content
        merged.title = merged.title or other.title
    if merged.missing_fields:
        merged.partial = True
        merged.failure = ExtractionFailure(
            category="fields_missing",
            message=f"Could not extract requested fields: {', '.join(merged.missing_fields)}",
            retryable=True,
        )
    elif merged.failure and merged.failure.category == "fields_missing":
        merged.failure = None
        merged.partial = not bool(merged.content)
    return merged


async def _spectra_is_connected(task: ExtractionTask) -> bool:
    """Check Spectra before any Playwright launch so a live Chrome is reused."""
    base_url = str(task.metadata.get("spectra_base_url", DEFAULT_SPECTRA_BASE_URL)).rstrip("/")
    timeout = httpx.Timeout(task.timeout_seconds, connect=min(task.timeout_seconds, ORCHESTRATION_CONNECT_TIMEOUT_SECONDS))
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(f"{base_url}/extension_status", json={})
        response.raise_for_status()
        return bool(response.json().get("extension_connected"))


async def _spectra_extract(task: ExtractionTask, check_connection: bool = True) -> UnifiedExtractionResult:
    """Use Spectra's existing extension in a temporary background tab."""
    base_url = str(task.metadata.get("spectra_base_url", DEFAULT_SPECTRA_BASE_URL)).rstrip("/")
    timeout = httpx.Timeout(task.timeout_seconds, connect=min(task.timeout_seconds, ORCHESTRATION_CONNECT_TIMEOUT_SECONDS))
    async with httpx.AsyncClient(timeout=timeout) as client:
        if check_connection:
            status_response = await client.post(f"{base_url}/extension_status", json={})
            status_response.raise_for_status()
            status = status_response.json()
            if not status.get("extension_connected"):
                raise ConnectionError("Spectra server is running, but its Chrome extension is not connected.")
        response = await client.post(
            f"{base_url}/browser_extract_url",
            json={
                "url": str(task.url),
                "fields": task.fields,
                "session_id": task.session_id or "default",
                "max_chars": task.max_chars,
                "include_network": task.include_network,
            },
        )
        response.raise_for_status()
        normalized = UnifiedExtractionResult.model_validate(response.json())
        normalized.engine_used = EngineName.SPECTRA_CHROME
        normalized.content = normalized.content[:task.max_chars]
        return normalized


async def scrape_flexible(task: ExtractionTask) -> UnifiedExtractionResult:
    """Try HTTP, reuse connected Spectra Chrome, then launch Playwright if needed."""
    attempts = []
    best_partial: Optional[UnifiedExtractionResult] = None
    parsed = urlparse(str(task.url))
    suffix = parsed.path.lower().rsplit(".", 1)[-1] if "." in parsed.path else ""
    if suffix in {"pdf", "docx", "xlsx"}:
        try:
            if suffix == "pdf":
                data = await extract_pdf_from_url(str(task.url), timeout=task.timeout_seconds)
                content = data.get("markdown", "")
                structured = {"metadata": data.get("metadata", {}), "pages": data.get("pages", [])}
                title = data.get("title", "")
                tables = []
            elif suffix == "docx":
                data = await extract_docx_from_url(str(task.url), timeout=task.timeout_seconds)
                content = data.get("markdown", "")
                structured = {"word_count": data.get("word_count", 0), "paragraph_count": data.get("total_paragraphs", 0)}
                title = data.get("file_name", "")
                tables = data.get("tables", [])
            else:
                data = await extract_xlsx_from_url(
                    str(task.url),
                    max_rows=int(task.metadata.get("max_rows", ORCHESTRATION_MAX_DOCUMENT_ROWS)),
                    timeout=task.timeout_seconds,
                )
                content = data.get("markdown", "")
                structured = {"sheets": data.get("sheets", []), "sheet_count": data.get("total_sheets", 0)}
                title = data.get("file_name", "")
                tables = data.get("sheets", [])

            failed = bool(data.get("error")) or not bool(content)
            attempts.append(AttemptRecord(
                engine=EngineName.INFINITY_DOCUMENT,
                status="failed" if failed else "success",
                reason="document_extraction_error" if failed else None,
                detail=data.get("error") if failed else None,
            ))
            return UnifiedExtractionResult(
                url=str(task.url),
                title=title,
                content=str(content)[:task.max_chars],
                structured_data=structured,
                tables=tables,
                engine_used=EngineName.INFINITY_DOCUMENT,
                attempts=attempts,
                partial=failed or len(str(content)) > task.max_chars,
                failure=(ExtractionFailure(category="document_extraction_failed", message=str(data.get("error") or "Document contained no extractable text.")) if failed else None),
            )
        except Exception as exc:
            return UnifiedExtractionResult(
                url=str(task.url),
                engine_used=EngineName.INFINITY_DOCUMENT,
                attempts=[AttemptRecord(engine=EngineName.INFINITY_DOCUMENT, status="failed", reason="document_exception", detail=str(exc))],
                partial=True,
                failure=ExtractionFailure(category="document_extraction_failed", message=str(exc), retryable=True),
            )

    if task.preferred_engine == EngineName.SPECTRA_CHROME:
        try:
            if await _spectra_is_connected(task):
                result = await _spectra_extract(task, check_connection=False)
                result.attempts = [AttemptRecord(
                    engine=EngineName.SPECTRA_CHROME,
                    status="success" if result.content else "partial",
                    reason="preferred_engine",
                )]
                return result
        except Exception as exc:
            attempts.append(AttemptRecord(
                engine=EngineName.SPECTRA_CHROME,
                status="unavailable",
                reason="preferred_engine_unavailable",
                detail=str(exc),
            ))

    escalation_reason = "preferred_browser" if task.preferred_engine == EngineName.INFINITY_BROWSER else None
    if task.preferred_engine != EngineName.INFINITY_BROWSER:
        try:
            fast_result = await fetch_url_fast(str(task.url), timeout=task.timeout_seconds)
            normalized = UnifiedExtractionResult.from_infinity_result(fast_result)
            normalized.engine_used = EngineName.INFINITY_HTTP
            _extract_requested_fields(normalized, fast_result.raw_html, task.fields)
            escalation_reason = "requested_fields_missing" if normalized.missing_fields else _needs_browser_escalation(fast_result)
            attempts.append(AttemptRecord(
                engine=EngineName.INFINITY_HTTP,
                status="success" if not escalation_reason else ("partial" if fast_result.content_text else "failed"),
                reason=escalation_reason,
            ))
            if normalized.content:
                best_partial = normalized
            if not escalation_reason:
                normalized.attempts = attempts
                if len(normalized.content) > task.max_chars:
                    normalized.content = normalized.content[: task.max_chars]
                    normalized.partial = True
                return normalized
        except Exception as exc:
            escalation_reason = "http_exception"
            attempts.append(AttemptRecord(engine=EngineName.INFINITY_HTTP, status="failed", reason=escalation_reason, detail=str(exc)))

    # Prefer the already-connected user browser. Do not launch a Playwright
    # browser when Spectra reports an active extension connection.
    try:
        spectra_connected = await _spectra_is_connected(task)
    except Exception as exc:
        spectra_connected = False
        attempts.append(AttemptRecord(
            engine=EngineName.SPECTRA_CHROME,
            status="unavailable",
            reason="connection_check_failed",
            detail=str(exc),
        ))

    if spectra_connected:
        try:
            result = await _spectra_extract(task, check_connection=False)
            attempts.append(AttemptRecord(
                engine=EngineName.SPECTRA_CHROME,
                status="success" if result.content else "partial",
                reason=escalation_reason,
            ))
            result.attempts = attempts
            if best_partial is not None:
                result = _merge_extraction_results(best_partial, result, task.fields)
                result.attempts = attempts
            if result.content:
                return result
            if best_partial is not None:
                best_partial.attempts = attempts
                best_partial.partial = True
                best_partial.failure = ExtractionFailure(
                    category="connected_browser_empty",
                    message="Connected Chrome returned no visible text; preserving Infinity's partial result.",
                )
                return best_partial
        except Exception as exc:
            attempts.append(AttemptRecord(engine=EngineName.SPECTRA_CHROME, status="failed", reason="connected_browser_failed", detail=str(exc)))
            if best_partial is not None:
                best_partial.attempts = attempts
                best_partial.partial = True
                best_partial.failure = ExtractionFailure(
                    category="connected_browser_failed",
                    message=f"Connected Chrome failed; preserving Infinity's partial result: {exc}",
                )
                return best_partial
            return UnifiedExtractionResult(
                url=str(task.url), attempts=attempts, partial=True,
                failure=ExtractionFailure(category="connected_browser_failed", message=str(exc)),
            )
        # A reported connection should not fall through into Playwright,
        # including the rare case where the extraction response was empty.
        return result

    try:
        browser_result = await fetch_url_browser(str(task.url), wait_seconds=ORCHESTRATION_BROWSER_WAIT_SECONDS, timeout=task.timeout_seconds)
        normalized = UnifiedExtractionResult.from_infinity_result(browser_result)
        normalized.engine_used = EngineName.INFINITY_BROWSER
        _extract_requested_fields(normalized, browser_result.raw_html, task.fields)
        browser_reason = "requested_fields_missing" if normalized.missing_fields else _needs_browser_escalation(browser_result)
        attempts.append(AttemptRecord(
            engine=EngineName.INFINITY_BROWSER,
            status="success" if not browser_reason else ("partial" if browser_result.content_text else "failed"),
            reason=browser_reason,
        ))
        if normalized.content and (best_partial is None or len(normalized.content) > len(best_partial.content)):
            best_partial = normalized
        if not browser_reason:
            normalized.attempts = attempts
            if len(normalized.content) > task.max_chars:
                normalized.content = normalized.content[: task.max_chars]
                normalized.partial = True
            return normalized
        escalation_reason = browser_reason
    except Exception as exc:
        escalation_reason = "browser_exception"
        attempts.append(AttemptRecord(engine=EngineName.INFINITY_BROWSER, status="failed", reason=escalation_reason, detail=str(exc)))

    try:
        spectra_result = await _spectra_extract(task)
        spectra_result.attempts = attempts + [AttemptRecord(engine=EngineName.SPECTRA_CHROME, status="success" if spectra_result.content else "partial", reason=escalation_reason)]
        if not spectra_result.content:
            if best_partial is not None:
                best_partial.attempts = spectra_result.attempts
                best_partial.partial = True
                best_partial.failure = ExtractionFailure(
                    category="fallback_empty",
                    message="Spectra returned no visible text; returning the best partial result from Infinity.",
                )
                return best_partial
            spectra_result.failure = ExtractionFailure(
                category="all_engines_empty",
                message="HTTP, headless browser, and attached Chrome returned no usable page text.",
            )
        return spectra_result
    except Exception as exc:
        attempts.append(AttemptRecord(engine=EngineName.SPECTRA_CHROME, status="unavailable", reason=escalation_reason, detail=str(exc)))
        if best_partial is not None:
            best_partial.attempts = attempts
            best_partial.partial = True
            best_partial.failure = ExtractionFailure(
                category="fallback_unavailable",
                message=f"Returning partial Infinity content; Spectra fallback was unavailable: {exc}",
            )
            return best_partial
        return UnifiedExtractionResult(
            url=str(task.url),
            attempts=attempts,
            partial=True,
            failure=ExtractionFailure(
                category="all_engines_failed",
                message=f"Infinity HTTP and browser attempts did not yield complete text; Spectra fallback unavailable: {exc}",
            ),
        )
