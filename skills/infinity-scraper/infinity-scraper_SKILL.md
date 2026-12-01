---
name: infinity-scraper
description: >-
  World-Class Autonomous AI Playbook & Cognitive Reasoning Framework for InfinityScrape MCP Suite.
  Enables agents to scrape web content with HTTP and Playwright engines, render some dynamic SPAs,
  detect some bot challenges, try multiple search providers, crawl documentation trees,
  transcribe YouTube videos (Zero-GPU), extract PDF text, parse Reddit discussions & RSS feeds, extract image EXIF GPS geotags,
  time-travel via Wayback Machine, enumerate subdomains, fingerprint tech stacks, and execute multi-signal OSINT & GEOINT location intelligence.
---

# InfinityScrape MCP: Operational Guide (34 Tools)

This skill empowers any AI model (**Claude 3.7, GPT-4o, DeepSeek-R1/V3, Llama 3.3, Qwen, Antigravity IDE, Open WebUI**) with **god-tier data extraction, web intelligence, and multi-signal OSINT & GEOINT reconnaissance superpowers** on **Port 8000** (`http://127.0.0.1:8000/openapi.json` / `https://mcp1.taliyotechnologies.com`).

Capabilities include HTTP and Playwright extraction, search-provider fallbacks, document parsing, and OSINT lookups. Availability, page access, and extraction quality depend on the target and upstream services.

---

## 🧠 LLM Quick-Start & Cognitive Decision Flow

```
                     ┌───────────────────────────────────────────────┐
                     │          Research / Extraction Request        │
                     └───────────────────────┬───────────────────────┘
                                             │
      ┌──────────────────┬───────────────────┼───────────────────┬──────────────────┐
      ▼                  ▼                   ▼                   ▼                  ▼
[Single Webpage]    [Live Search]      [Media / Video]     [Company / Domain]   [Social / RSS]
      │                  │                   │                   │                  │
`scrape_url(url)`  `search_and_scrape`  `get_youtube_transcript` `osint_domain_recon` `extract_reddit_thread`
      │                  │                   │                   │                  │
(If thin/challenged ➔) (Provider fallback) (Caption-based transcript) `osint_tech_stack` `extract_rss_feed`
`scrape_dynamic`   DDG + HTML + Bing)  captions)           `osint_subdomains`
```

---

## Intent-to-Tool Matrix (34 Tools)

| Intent / Trigger in User Request | Primary Tool | Parameter Strategy |
| :--- | :--- | :--- |
| **Specific Webpage / Clean Markdown** | `scrape_url` | `url`, `engine='auto'`, `strip_ads=True`, `max_chars=50000`. |
| **Flexible multi-engine extraction** | `scrape_flexible` | `url`, optional `fields={"price": ".price"}` CSS map and `preferred_engine`; connected Spectra uses an isolated background tab and restores the prior tab. |
| **Live Internet Search / Anti-429** | `search_web` | `query`, `max_results=5`, `search_type='text'` (Auto 3-tier failover). |
| **Live Autonomous Web Research Report** | `search_and_scrape` | `query`, `max_results=4`, `use_browser=False`. |
| **Dynamic SPA / React / challenge pages** | `scrape_dynamic` | `url`, `scroll_depth=2`, `wait_seconds=2.0`; browser rendering may help, but challenges can still block extraction. |
| **Zero-Selector / Semantic Schema** | `extract_schema` | `url`, `schema={"title": "h1", "price": "price"}` (Auto JSON-LD & meta). |
| **Documentation Tree / Site Crawler** | `deep_crawl` | `start_url`, `path_prefix="/docs/"`, `max_depth=2`, `max_pages=5`, bounded `concurrency`, and `request_delay_seconds`. |
| **Structured Tables & JSON-LD Metadata** | `extract_structured` | `url`, `extract_tables=True`, `extract_metadata=True`. |
| **Batch Multi-URL Scraping** | `scrape_batch` | `urls=[...]`, `concurrency=4`, `use_browser=False`. |
| **Online PDF Document Parsing** | `extract_pdf` | `url`, `max_pages=20` (Streams bytes via TLS). |
| **YouTube Video / Podcast Transcription** | `get_youtube_transcript` | `url`, `with_timestamps=True`; depends on available captions and YouTube access. |
| **Person / Entity Public Recon Dossier** | `osint_deep_public_recon` | `name`, `location`, `organization`, `role_or_keywords`, `exclude_terms`. |
| **Address / Landmark / Street Geocoding** | `osint_geoint_lookup` | `location_query="Karol Bagh, New Delhi"`, `limit=3`. |
| **Location Entity Hierarchy Dorking** | `osint_location_entity_search` | `entity_name`, `city`, `street_or_landmark`, `postal_code`, `exclude_terms`. |
| **Domain SSL, WHOIS & RDAP Intel** | `osint_domain_recon` | `domain_or_url="target.com"`. |
| **Website Tech Stack Fingerprinting** | `osint_tech_stack` | `url="https://target.com"`. |
| **IP Geolocation, ISP & ASN Intel** | `osint_ip_lookup` | `ip_or_host="1.1.1.1"` or `"target.com"`. |
| **Global Handle / Alias Footprint Scan** | `osint_username_check` | `username` (Scans 25+ global developer & creator platforms). |
| **Precision Dorking with Boolean Filters**| `osint_search` | `query`, `site='gov.in'`, `filetype='pdf'`, `in_title=''`, `exclude_terms`. |
| **Deleted / Historical Page Snapshot** | `osint_wayback_time_machine` | `url`, `timestamp=""`, `list_snapshots=False` (HTTPS CDX). |
| **Subdomain Enumeration (API/Staging)** | `osint_subdomain_enumeration` | `domain="target.com"`, `limit=50` (Cert Transparency crt.sh). |
| **DNS Infrastructure & Mail Server Audit**| `osint_dns_audit` | `domain="target.com"`. |
| **Image EXIF Metadata & GPS Geotags** | `extract_image_exif` | `image_url` (Camera specs, timestamp, GPS map link). |
| **Reddit Discussion Post & Comments Tree** | `extract_reddit_thread_tool` | `url`, `max_comments=25`. |
| **RSS / Atom Feed News Monitor** | `extract_rss_feed_tool` | `feed_url`, `max_items=10`. |
| **Semantic RAG Chunker & Token Optimizer** | `optimize_rag_chunks` | `text_or_markdown`, `max_chunk_chars=2000`. |
| **Zero-Selector Contact & Lead Sheet** | `extract_contacts` | `url="https://target.com"` (Auto-extracts emails, phones, WhatsApp, GSTIN/CIN). |
| **SaaS Pricing Table & Matrix Extractor**| `extract_pricing_table` | `url="https://target.com/pricing"` (Auto-detects tiers, costs, billing, CTAs). |
| **Accordion & Schema FAQs Extractor** | `extract_faqs` | `url="https://target.com/faq"` (Extracts questions & answers via JSON-LD/HTML5). |
| **High-Speed XML Sitemap Ingestion** | `crawl_sitemap` | `sitemap_url="https://target.com/sitemap.xml"`, `max_urls=200` (Gzip & Index support). |
| **Domain Sitemap Discovery Radar** | `discover_sitemaps` | `base_url="https://target.com"` (Robots.txt & endpoint probing). |
| **Word (.docx) Document Streamer** | `extract_docx_document` | `url_or_path="https://.../report.docx"` (Markdown + tables without local disk bloat). |
| **Excel (.xlsx) Spreadsheet Streamer** | `extract_xlsx_spreadsheet`| `url_or_path="https://.../data.xlsx"` (Markdown tables & structured JSON records). |
| **Temporal Page Diff & Change Radar** | `compare_page_diff` | `old_content_or_url`, `new_content_or_url` (Detects price shifts & feature deltas). |


---

## Engines and practical limits

1. **Playwright browser reuse**:
   - The browser engine reuses a managed browser process where available. Startup time and page rendering vary by machine and target.
2. **Browser and HTTP request fingerprints**:
   - The browser engine applies some navigator and user-agent adjustments; the HTTP engine uses `primp` impersonation where installed. These do not make requests undetectable and cannot guarantee access.
3. **3-Tier Multi-Engine Search Failover**:
   - `DuckDuckGo API` ➡️ `DuckDuckGo HTML Lite` ➡️ `Bing HTML Fallback`.
   - Providers may still rate-limit, challenge, return no results, or be unreachable.
4. **Challenge detection**:
   - Some challenge pages are detected and reported for browser escalation; the tool does not solve Turnstile or guarantee challenge bypass.
5. **Challenge-page data fallback**:
   - If HTTP and connected-browser extraction both return a CAPTCHA/Cloudflare challenge, do not keep retrying the same page or click the challenge. Check whether the site offers an official public API, export, feed, or structured JSON endpoint for the same data.
   - Translate the user's filters into that endpoint's documented query parameters, then scrape the response with `scrape_flexible` (or fetch it through Spectra's `browser_extract_url` when the connected-browser path is required). Keep the original filters and pagination bounded; report the endpoint, applied filters, record count, and any truncation.
   - Example: iNaturalist's public observations API can filter `taxon_name`, `quality_grade`, `has[]=photos`, `place_id`, and `per_page`. A filtered Bombus observation query returned data although the HTML page showed a security challenge. This is a site-specific API fallback, not a general Cloudflare bypass; only use documented/public endpoints and do not claim the challenged page itself was extracted.
6. **Schema and metadata extraction (`extract_schema`)**:
   - `extract_schema` takes a dictionary map `{"business_name": "h2.title", "phone": "a[href^='tel:']"}`.
   - Supports directory scraping (JustDial, Indiamart, Maps) and automatically inspects `<script type="application/ld+json">` and OpenGraph meta tags when targeted CSS selectors are missing or randomized.

---

## ⚡ Multi-Tool Chaining Recipes

### 1. Autonomous Content-to-Blog Synthesis Pipeline
```
[User: "Write an in-depth article about this YouTube video / new tech release"]
   │
   ├──> Step 1: Call `get_youtube_transcript(url=...)` OR `scrape_url(url=...)`
   │    Extract key concepts, timestamps, and core technical substance.
   │
   ├──> Step 2: Call `search_and_scrape(query="[Tech] benchmarks 2026", max_results=3)`
   │    Gather industry benchmarks, competitive comparisons, and corroborating citations.
   │
   └──> Step 3: Pass synthesized 15/15 SEO content directly to `taliyo-admin-mcp`!
        Call `create_blog_post(...)` to publish directly to https://taliyotechnologies.com/blog.
```

### 2. The Comprehensive Target OSINT Dossier Recipe
```
[User: "Investigate company or person: Viraj / Taliyo Technologies"]
   │
   ├──> Step 1: Call `osint_subdomain_enumeration(domain="taliyotechnologies.com")`
   │    Enumerate all active staging, admin, and API infrastructure.
   │
   ├──> Step 2: Call `osint_dns_audit(domain="taliyotechnologies.com")`
   │    Map Cloudflare CDN, MX mail gateways, and SPF/DKIM records.
   │
   ├──> Step 3: Call `osint_tech_stack(url="https://taliyotechnologies.com")`
   │    Identify Next.js, Supabase, Tailwind, and hosting edge nodes.
   │
   ├──> Step 4: Call `osint_deep_public_recon(name="Viraj", organization="Taliyo Technologies")`
   │    Cross-correlate GitHub, LinkedIn, patents, registries, and corporate filings.
   │
   └──> Step 5: Synthesize structured Intelligence Dossier with zero guesswork.
```

---

## 🧬 Dynamic Cognitive Reasoning & Combinatorial Pattern Engine

> **Agent guidance**: Choose from the 34 registered tools based on the requested data and compose a workflow where each step can provide useful input to the next. Results depend on target availability and source coverage.

```
                    ┌───────────────────────────────────────────────┐
                    │    THE 4 CORE PRIMITIVE SEED ARCHETYPES       │
                    └───────────────────────┬───────────────────────┘
                                            │
         ┌──────────────────┬───────────────┴───────────────┬──────────────────┐
         ▼                  ▼                               ▼                  ▼
┌──────────────────┐ ┌───────────────────────────┐ ┌──────────────────┐ ┌────────────────────────┐
│  [Archetype A]   │ │       [Archetype B]       │ │  [Archetype C]   │ │     [Archetype D]      │
│  Wide-Spectrum   │ │     Deep Extraction &     │ │ Cross-Correlated │ │    Temporal Delta &    │
│  Recon Harvest   │ │  Multi-Format Distillation│ │   Triangulation  │ │   Semantic Synthesis   │
│                  │ │                           │ │                  │ │                        │
│ • search_web     │ │ • scrape_url              │ │ • osint_deep_... │ │ • osint_wayback_...    │
│ • search_and_... │ │ • scrape_dynamic          │ │ • osint_username │ │ • deep_crawl           │
│ • osint_search   │ │ • extract_schema          │ │ • osint_domain   │ │ • scrape_batch         │
│ • osint_subdom...│ │ • extract_pdf             │ │ • osint_geoint   │ │ • optimize_rag_chunks  │
│ • extract_rss    │ │ • get_youtube_transcript  │ │ • extract_exif   │ │                        │
│                  │ │ • extract_reddit_thread   │ │ • osint_tech_stk │ │                        │
└──────────────────┘ └───────────────────────────┘ └──────────────────┘ └────────────────────────┘
```

### 🧩 Dynamic Combinatorial Algebra: Compose Infinite Workflows
To solve any arbitrary goal, dynamically synthesize an emergent pattern by chaining 2 to 4 primitives:

$$\text{Emergent Pattern} = \text{Seed}_i \xrightarrow{\text{Data Hand-off}} \text{Seed}_j \xrightarrow{\text{Refinement}} \text{Seed}_k$$

#### 🔮 Exemplar Emergent Combinations (Generated on the Fly):

1. **Competitor Strategic Drift & Pricing Delta Engine ($D \rightarrow B \rightarrow B$)**:
   - `osint_wayback_time_machine(url, timestamp="20250101")` (Snapshot from 1 year ago)
   - `scrape_url(url)` (Current live page)
   - `extract_schema(schema={"tier": ".plan-name", "price": ".amount"})`
   - *Result*: Pinpoint exactly how much pricing increased, what features were removed, and detect silent terms-of-service shifts.

2. **Physical & Digital Business Legitimacy Audit ($A \rightarrow C \rightarrow B$)**:
   - `osint_location_entity_search(entity_name, city, street)`
   - `osint_geoint_lookup(location_query)` (Validate physical GPS existence via OpenStreetMap)
   - `osint_domain_recon` + `osint_tech_stack` (Verify digital footprint and SSL integrity)
   - `extract_structured(url, extract_tables=True)` (Extract registered office directors and corporate filings)
   - *Result*: Zero-hallucination due diligence report on vendors, agencies, or lead targets.

3. **Multi-Modal Research Paper & Video Synthesis ($B \rightarrow B \rightarrow D$)**:
   - `extract_pdf(url=arxiv_paper_url)` (Ingest dense research equations & architecture text)
   - `get_youtube_transcript(url=author_conference_talk)` (Extract high-level intuitive explanations)
   - `optimize_rag_chunks(max_chunk_chars=1500)` (Slice both into cohesive token chunks for RAG embedding)
   - *Result*: High-density executive digest combining academic rigor with spoken commentary.

4. **Real-Time Sentiment Radar & Crisis Intelligence ($A \rightarrow B \rightarrow A$)**:
   - `extract_rss_feed_tool(feed_url, max_items=15)` (Detect breaking news / security incident alert)
   - `extract_reddit_thread_tool(url=discussion_url)` (Harvest unfiltered consumer & community sentiment)
   - `osint_search(query="site:twitter.com OR site:linkedin.com incident", exclude_terms="marketing")`
   - *Result*: Real-time 360-degree PR & technical post-mortem report before official releases.

5. **Exposed Attack-Surface & Internal Infrastructure Mapping ($A \rightarrow C \rightarrow C$)**:
   - `osint_subdomain_enumeration(domain="company.com")` (Harvest staging, test, and auth subdomains)
   - `osint_dns_audit` + `osint_ip_lookup` (Map hosting IP providers, cloud egress, and SPF misconfigurations)
   - `extract_image_exif(image_url="company_team_photo.jpg")` (Extract hidden camera metadata and GPS coordinates)
   - *Result*: Comprehensive cyber reconnaissance dossier mapping internal systems without intrusive port scans.

