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


def test_agent_supplied_css_fields_report_coverage():
    result = UnifiedExtractionResult(url="https://target.test/")
    html = "<html><h1>Report</h1><span class='cost'>$18</span></html>"

    orchestration._extract_requested_fields(result, html, {"title": "h1", "price": ".price"})

    assert result.extracted_fields == {"title": "Report", "price": None}
    assert result.missing_fields == ["price"]
    assert result.partial is True
    assert result.quality_summary["field_coverage"] == 0.5


def test_extraction_task_bounds_css_field_selectors():
    with pytest.raises(ValueError, match="non-empty"):
        ExtractionTask(url="https://target.test/", fields={"price": " "})
    with pytest.raises(ValueError, match="2000 characters"):
        ExtractionTask(url="https://target.test/", fields={"price": "x" * 2001})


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
        assert task.fields == {"title": "h1"}
        return UnifiedExtractionResult(
            url=str(task.url),
            content="fetched by fake engine",
            engine_used=EngineName.INFINITY_HTTP,
        )

    monkeypatch.setattr(server, "run_flexible_scrape", fake_orchestrator)

    result = await server.scrape_flexible(url="example.test", fields={"title": "h1"}, use_cache=False)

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
async def test_missing_css_fields_fall_through_and_merge_results(monkeypatch):
    async def fake_fast(*args, **kwargs):
        return ExtractionResult(
            url="https://example.test/product",
            title="Product",
            content_markdown="Product page",
            content_text="Product page",
            raw_html="<h1>Product</h1>",
            status_code=200,
        )

    async def connected(task):
        return True

    async def fake_spectra(task, check_connection=True):
        assert task.fields == {"title": "h1", "price": ".price"}
        return UnifiedExtractionResult(
            url=str(task.url),
            content="Product page with dynamic price",
            engine_used=EngineName.SPECTRA_CHROME,
            requested_fields=["title", "price"],
            extracted_fields={"title": "Product", "price": "$24"},
        )

    async def should_not_launch_playwright(*args, **kwargs):
        raise AssertionError("connected Spectra should handle the missing field")

    monkeypatch.setattr(orchestration, "fetch_url_fast", fake_fast)
    monkeypatch.setattr(orchestration, "_spectra_is_connected", connected)
    monkeypatch.setattr(orchestration, "_spectra_extract", fake_spectra)
    monkeypatch.setattr(orchestration, "fetch_url_browser", should_not_launch_playwright)

    task = ExtractionTask(url="https://example.test/product", fields={"title": "h1", "price": ".price"})
    result = await orchestration.scrape_flexible(task)

    assert result.extracted_fields == {"title": "Product", "price": "$24"}
    assert result.missing_fields == []
    assert result.quality_summary["field_coverage"] == 1.0
    assert result.engine_used == EngineName.SPECTRA_CHROME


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
            if url.endswith("/browser_extract_url"):
                assert json["url"] == "https://example.test/"
                assert json["include_network"] is True
                return FakeResponse({
                    "url": json["url"],
                    "title": "Example",
                    "content": "Readable text",
                    "engine_used": "spectra_chrome",
                    "network_data": [{"request_id": "new", "url": "https://example.test/api"}],
                })
            raise AssertionError(url)

    monkeypatch.setattr(orchestration.httpx, "AsyncClient", FakeClient)
    task = ExtractionTask(url="https://example.test/", include_network=True)

    result = await orchestration._spectra_extract(task)

    assert calls == ["extension_status", "browser_extract_url"]
    assert [item["request_id"] for item in result.network_data] == ["new"]
