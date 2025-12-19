# Lyftr AI — Universal Website Scraper (MVP)

FastAPI application that scrapes static HTML, falls back to Playwright for JS rendering, performs basic interactions, and exposes a minimal UI plus JSON API.

## Run locally

```bash
chmod +x run.sh
./run.sh
```

The script creates a virtual environment, installs dependencies and Playwright Chromium, then starts the server at `http://localhost:8000`.

## API

- `GET /healthz` → `{ "status": "ok" }`
- `POST /scrape` with body `{ "url": "https://example.com" }` → structured sections JSON (always returns JSON with partial results + errors).

## Frontend

`GET /` serves a small UI to enter a URL, trigger scrape, browse sections, view JSON, and download the full response.

## Suggested test URLs

- Static page: https://www.wikipedia.org/
- JS-rendered with tabs: https://vercel.com/docs
- Pagination / infinite scroll: https://news.ycombinator.com/news?p=2 (scroll/next), or https://infinite-scroll.com/demo/full-page/

## Known limitations

- Heavy anti-bot pages may still block Playwright.
- Complex nested section semantics are simplified; classification is heuristic.
- Timeout settings are conservative to avoid hangs; very slow sites may return partial data.

