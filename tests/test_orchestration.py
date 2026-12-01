"""Focused tests for cross-engine routing decisions."""

import pytest

from infinity_scraper.contracts import EngineName, ExtractionTask, UnifiedExtractionResult
from infinity_scraper.extractors.content import ExtractionResult
from infinity_scraper import orchestration


async def _async_value(value):
    return value


def _result(text: str, status: int = 200) -> ExtractionResult:
    return ExtractionResult(
        url="https://example.test/page",
        title="Example",
        content_markdown=text,
        content_text=text,
        raw_html=f"<html><body>{text}</body></html>",
        status_code=status,
    )


def test_escalation_classifies_http_and_thin_content():
    assert orchestration._needs_browser_escalation(_result("blocked", 403)) == "http_403"
    assert orchestration._needs_browser_escalation(_result("Error scraping page: connection refused " * 10, 500)) == "http_500"
    assert orchestration._needs_browser_escalation(_result("tiny")) == "thin_content"
    assert orchestration._needs_browser_escalation(_result("Sign in to continue")) == "login_required"
    assert orchestration._needs_browser_escalation(_result("useful " * 80)) is None


@pytest.mark.asyncio
async def test_mcp_tool_registry_has_all_34_tools():
    from infinity_scraper.server import mcp

    tools = await mcp.list_tools()
    names = {tool.name for tool in tools}
    assert len(names) == 34
    assert {"scrape_flexible", "scrape_url", "extract_pdf", "extract_docx_document", "extract_xlsx_spreadsheet"} <= names


@pytest.mark.asyncio
async def test_flexible_mcp_wrapper_normalizes_url_and_returns_contract(monkeypatch):
    from infinity_scraper import server

    async def fake_orchestrator(task):
        assert str(task.url) == "https://example.test/"
        return UnifiedExtractionResult(
            url=str(task.url),
            content="fetched by fake engine",
            engine_used=EngineName.INFINITY_HTTP,
        )

    monkeypatch.setattr(server, "run_flexible_scrape", fake_orchestrator)

    result = await server.scrape_flexible(url="example.test", use_cache=False)

    assert result["content"] == "fetched by fake engine"
    assert result["engine_used"] == EngineName.INFINITY_HTTP.value


@pytest.mark.asyncio
async def test_thin_html_falls_through_to_spectra(monkeypatch):
    calls = []

    async def fake_fast(*args, **kwargs):
        calls.append("http")
        return _result("thin")

    async def fake_browser(*args, **kwargs):
        calls.append("browser")
        return _result("still thin")

    async def fake_spectra(task, check_connection=True):
        calls.append("spectra")
        return UnifiedExtractionResult(url=str(task.url), content="page from Chrome", engine_used=EngineName.SPECTRA_CHROME)

    monkeypatch.setattr(orchestration, "fetch_url_fast", fake_fast)
    monkeypatch.setattr(orchestration, "fetch_url_browser", fake_browser)
    monkeypatch.setattr(orchestration, "_spectra_is_connected", lambda task: _async_value(False))
    monkeypatch.setattr(orchestration, "_spectra_extract", fake_spectra)

    result = await orchestration.scrape_flexible(ExtractionTask(url="https://example.test/page"))

    assert calls == ["http", "browser", "spectra"]
    assert result.content == "page from Chrome"
    assert [attempt.engine for attempt in result.attempts] == [
        EngineName.INFINITY_HTTP,
        EngineName.INFINITY_BROWSER,
        EngineName.SPECTRA_CHROME,
    ]


@pytest.mark.asyncio
async def test_pdf_routes_to_document_extractor(monkeypatch):
    async def fake_pdf(url, timeout=30):
        return {"title": "Report", "markdown": "# Report\nText", "pages": [{"page_number": 1}], "metadata": {"author": "A"}}

    monkeypatch.setattr(orchestration, "extract_pdf_from_url", fake_pdf)
    result = await orchestration.scrape_flexible(ExtractionTask(url="https://example.test/report.pdf?download=1"))

    assert result.engine_used == EngineName.INFINITY_DOCUMENT
    assert result.title == "Report"
    assert result.structured_data["pages"] == [{"page_number": 1}]


@pytest.mark.asyncio
async def test_partial_content_is_preserved_if_spectra_is_unavailable(monkeypatch):
    async def fake_fast(*args, **kwargs):
        return _result("some partial page text")

    async def fake_browser(*args, **kwargs):
        return _result("tiny")

    async def fake_spectra(task):
        raise ConnectionError("bridge offline")

    monkeypatch.setattr(orchestration, "fetch_url_fast", fake_fast)
    monkeypatch.setattr(orchestration, "fetch_url_browser", fake_browser)
    monkeypatch.setattr(orchestration, "_spectra_is_connected", lambda task: _async_value(False))
    monkeypatch.setattr(orchestration, "_spectra_extract", fake_spectra)

    result = await orchestration.scrape_flexible(ExtractionTask(url="https://example.test/page"))

    assert result.content == "some partial page text"
    assert result.engine_used == EngineName.INFINITY_HTTP
    assert result.partial is True
    assert result.failure.category == "fallback_unavailable"


@pytest.mark.asyncio
async def test_connected_spectra_is_used_without_playwright(monkeypatch):
    async def fake_fast(*args, **kwargs):
        return _result("thin")

    async def connected(task):
        return True

    async def fake_spectra(task, check_connection=True):
        assert check_connection is False
        return UnifiedExtractionResult(url=str(task.url), content="visible Chrome page", engine_used=EngineName.SPECTRA_CHROME)

    async def should_not_launch_playwright(*args, **kwargs):
        raise AssertionError("Playwright must not launch when Spectra is connected")

    monkeypatch.setattr(orchestration, "fetch_url_fast", fake_fast)
    monkeypatch.setattr(orchestration, "_spectra_is_connected", connected)
    monkeypatch.setattr(orchestration, "_spectra_extract", fake_spectra)
    monkeypatch.setattr(orchestration, "fetch_url_browser", should_not_launch_playwright)

    result = await orchestration.scrape_flexible(ExtractionTask(url="https://example.test/page"))
    assert result.engine_used == EngineName.SPECTRA_CHROME
    assert result.content == "visible Chrome page"
    assert all(attempt.engine != EngineName.INFINITY_BROWSER for attempt in result.attempts)


@pytest.mark.asyncio
async def test_spectra_network_capture_returns_only_new_same_origin_requests(monkeypatch):
    calls = []

    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class FakeClient:
        def __init__(self, **kwargs):
            self.network_calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json):
            calls.append(url.rsplit("/", 1)[-1])
            if url.endswith("/extension_status"):
                return FakeResponse({"extension_connected": True})
            if url.endswith("/network_list"):
                self.network_calls += 1
                if self.network_calls == 1:
                    return FakeResponse([{"request_id": "old"}])
                return FakeResponse([
                    {"request_id": "old", "url": "https://example.test/old"},
                    {"request_id": "new", "url": "https://example.test/api"},
                    {"request_id": "other", "url": "https://cdn.test/file.js"},
                ])
            if url.endswith("/browser_navigate"):
                return FakeResponse({"success": True})
            if url.endswith("/page_text"):
                return FakeResponse({"url": "https://example.test/", "title": "Example", "text": "Readable text"})
            raise AssertionError(url)

    async def no_wait(_):
        return None

    monkeypatch.setattr(orchestration.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(orchestration.asyncio, "sleep", no_wait)
    task = ExtractionTask(url="https://example.test/", include_network=True)

    result = await orchestration._spectra_extract(task)

    assert calls == ["extension_status", "network_list", "browser_navigate", "page_text", "network_list"]
    assert [item["request_id"] for item in result.network_data] == ["new"]
