"""Offline validation tests for bounded crawler inputs."""

import pytest

from infinity_scraper.engines.crawler import crawl_site


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_pages": 0},
        {"max_pages": 501},
        {"max_depth": -1},
        {"max_depth": 11},
        {"concurrency": 0},
        {"concurrency": 21},
        {"request_delay_seconds": -0.01},
        {"request_delay_seconds": 10.01},
    ],
)
@pytest.mark.asyncio
async def test_crawler_rejects_out_of_bounds_without_network(kwargs):
    with pytest.raises(ValueError):
        await crawl_site("https://target.test/docs", **kwargs)


@pytest.mark.parametrize("url", ["target.test/docs", "file:///tmp/private", "https:///missing-host"])
@pytest.mark.asyncio
async def test_crawler_rejects_invalid_start_url_without_network(url):
    with pytest.raises(ValueError, match="valid HTTP or HTTPS URL"):
        await crawl_site(url)
