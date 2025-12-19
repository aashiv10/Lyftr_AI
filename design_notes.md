# Static vs JS Fallback
- First fetch uses `httpx` with redirects and timeout. Parsed via BeautifulSoup.
- Content sufficiency check: if no sections or all text lengths below threshold, we escalate to Playwright.
- Playwright reuses the same parsing pipeline so section logic stays consistent.

# Wait Strategy for JS
- `page.goto(..., wait_until="networkidle")` for initial load.
- After clicks/scrolls, small `wait_for_timeout` gaps (700–800ms) let content hydrate.
- Overall context timeout kept moderate (20s) to avoid hanging on blocked resources.

# Click & Scroll Strategy
- Attempt to dismiss cookie banners with common consent text.
- Try tab/load-more selectors (`text=load more`, `text=show more`, `text=next`, `[role='tab']`, `.tab`) and log successful clicks.
- Perform at least three scroll iterations using `mouse.wheel` to trigger lazy loading/pagination.
- Record actions under `interactions` (clicks, scroll count, visited pages).

# Section Grouping & Labels
- Prefer semantic landmarks (`header`, `nav`, `main`, `section`, `footer`).
- Fallback to whole body if no landmarks exist.
- Label derived from first heading in the element; otherwise from first 5–7 words of text.
- Section type heuristic maps tag names to types; default `unknown`.

# Noise Filtering & Truncation
- Strip common noisy elements by CSS selectors containing cookie/modal/banner keywords or modal roles.
- Raw HTML snippet is truncated to 1200 characters with a `truncated` flag.

