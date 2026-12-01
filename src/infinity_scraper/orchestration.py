"""Coordinate Infinity engines with an optional local Spectra Chrome bridge."""

import asyncio
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import httpx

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


async def _spectra_is_connected(task: ExtractionTask) -> bool:
    """Check Spectra before any Playwright launch so a live Chrome is reused."""
    base_url = str(task.metadata.get("spectra_base_url", DEFAULT_SPECTRA_BASE_URL)).rstrip("/")
    timeout = httpx.Timeout(task.timeout_seconds, connect=min(task.timeout_seconds, ORCHESTRATION_CONNECT_TIMEOUT_SECONDS))
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(f"{base_url}/extension_status", json={})
        response.raise_for_status()
        return bool(response.json().get("extension_connected"))


async def _spectra_extract(task: ExtractionTask, check_connection: bool = True) -> UnifiedExtractionResult:
    """Use Spectra's existing local OpenAPI bridge and the user's attached tab."""
    base_url = str(task.metadata.get("spectra_base_url", DEFAULT_SPECTRA_BASE_URL)).rstrip("/")
    timeout = httpx.Timeout(task.timeout_seconds, connect=min(task.timeout_seconds, ORCHESTRATION_CONNECT_TIMEOUT_SECONDS))
    async with httpx.AsyncClient(timeout=timeout) as client:
        network_baseline = set()
        network_error = None
        if check_connection:
            status_response = await client.post(f"{base_url}/extension_status", json={})
            status_response.raise_for_status()
            status = status_response.json()
            if not status.get("extension_connected"):
                raise ConnectionError("Spectra server is running, but its Chrome extension is not connected.")

        if task.include_network:
            try:
                baseline_response = await client.post(
                    f"{base_url}/network_list",
                    json={"session_id": task.session_id or "default", "limit": 200},
                )
                baseline_response.raise_for_status()
                network_baseline = {
                    str(item.get("request_id")) for item in baseline_response.json()
                    if item.get("request_id")
                }
            except Exception as exc:
                network_error = str(exc)

        nav_response = await client.post(
            f"{base_url}/browser_navigate",
            json={"url": str(task.url), "session_id": task.session_id or "default"},
        )
        nav_response.raise_for_status()
        nav = nav_response.json()
        if isinstance(nav, dict) and nav.get("success") is False:
            raise RuntimeError(nav.get("error") or nav.get("message") or "Spectra navigation failed.")

        await asyncio.sleep(min(1.5, task.timeout_seconds / 4))
        text_response = await client.post(
            f"{base_url}/page_text",
            json={
                "session_id": task.session_id or "default",
                "max_chars": task.max_chars,
            },
        )
        text_response.raise_for_status()
        page = text_response.json()
        network_data = []
        if task.include_network:
            try:
                network_response = await client.post(
                    f"{base_url}/network_list",
                    json={"session_id": task.session_id or "default", "limit": 200},
                )
                network_response.raise_for_status()
                page_host = (urlparse(str(page.get("url") or task.url)).hostname or "").lower()
                network_data = [
                    item for item in network_response.json()
                    if str(item.get("request_id", "")) not in network_baseline
                    and (urlparse(str(item.get("url", ""))).hostname or "").lower() == page_host
                ]
            except Exception as exc:
                network_error = network_error or str(exc)
        normalized_data = page.get("extraction")
        if normalized_data:
            normalized = UnifiedExtractionResult.model_validate(normalized_data)
            normalized.content = normalized.content[: task.max_chars]
            if len(str(normalized_data.get("content", ""))) > task.max_chars:
                normalized.partial = True
            normalized.engine_used = EngineName.SPECTRA_CHROME
            normalized.network_data = network_data
            if network_error:
                normalized.partial = True
                normalized.failure = ExtractionFailure(
                    category="network_capture_failed",
                    message=f"Page text was extracted, but network capture failed: {network_error}",
                )
            return normalized
        content = str(page.get("text", ""))[: task.max_chars]
        return UnifiedExtractionResult(
            url=str(page.get("url") or task.url),
            title=str(page.get("title") or ""),
            content=content,
            network_data=network_data,
            engine_used=EngineName.SPECTRA_CHROME,
            confidence=0.0,
            partial=not bool(content) or bool(network_error),
            failure=(
                ExtractionFailure(
                    category="network_capture_failed",
                    message=f"Page text was extracted, but network capture failed: {network_error}",
                )
                if network_error
                else ExtractionFailure(
                    category="empty_content",
                    message="Spectra opened the page but returned no visible text.",
                    suggested_engine=EngineName.INFINITY_HTTP,
                )
                if not content
                else None
            ),
        )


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
            escalation_reason = _needs_browser_escalation(fast_result)
            attempts.append(AttemptRecord(
                engine=EngineName.INFINITY_HTTP,
                status="success" if not escalation_reason else ("partial" if fast_result.content_text else "failed"),
                reason=escalation_reason,
            ))
            normalized = UnifiedExtractionResult.from_infinity_result(fast_result)
            normalized.engine_used = EngineName.INFINITY_HTTP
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
        browser_reason = _needs_browser_escalation(browser_result)
        attempts.append(AttemptRecord(
            engine=EngineName.INFINITY_BROWSER,
            status="success" if not browser_reason else ("partial" if browser_result.content_text else "failed"),
            reason=browser_reason,
        ))
        normalized = UnifiedExtractionResult.from_infinity_result(browser_result)
        normalized.engine_used = EngineName.INFINITY_BROWSER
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
