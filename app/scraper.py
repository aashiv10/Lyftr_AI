import asyncio
import re
import uuid
from datetime import datetime
from typing import Any, Dict, List, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, SoupStrainer
from playwright.async_api import async_playwright

TEXT_MIN_LEN = 200
HTML_TRUNCATE = 1200
SCROLL_DEPTH = 3

NOISE_SELECTORS = [
    "[role='dialog']",
    "[aria-modal='true']",
    "[class*='cookie']",
    "[id*='cookie']",
    "[class*='modal']",
    "[class*='popup']",
    "[class*='banner']",
]


def validate_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


async def fetch_static(url: str) -> Tuple[str, str]:
    async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
        resp = await client.get(url, headers={"User-Agent": "LyftrBot/1.0"})
        resp.raise_for_status()
        return resp.text, str(resp.url)


async def fetch_playwright(url: str) -> Tuple[str, str, Dict[str, Any]]:
    interactions = {"clicks": [], "scrolls": 0, "pages": []}
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto(url, wait_until="networkidle", timeout=20000)
        interactions["pages"].append(page.url)

        # Try to close cookie banners quickly
        for text in ["accept", "agree", "close", "got it"]:
            try:
                btn = await page.query_selector(f"text={text}")
                if btn:
                    await btn.click()
                    interactions["clicks"].append(f"click:{text}")
                    break
            except Exception:
                pass

        # Attempt to click tab or load more buttons
        candidate_selectors = [
            "text=load more",
            "text=show more",
            "text=next",
            "text=more",
            "[role='tab']",
            ".tab",
        ]
        for sel in candidate_selectors:
            try:
                el = await page.query_selector(sel)
                if el:
                    await el.click()
                    interactions["clicks"].append(f"click:{sel}")
                    await page.wait_for_timeout(800)
            except Exception:
                continue

        # Scroll to collect dynamic content
        for _ in range(SCROLL_DEPTH):
            await page.mouse.wheel(0, 2000)
            interactions["scrolls"] += 1
            await page.wait_for_timeout(700)

        html = await page.content()
        final_url = page.url
        await context.close()
        await browser.close()
        return html, final_url, interactions


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def truncate_html(html: str) -> Tuple[str, bool]:
    if len(html) <= HTML_TRUNCATE:
        return html, False
    return html[:HTML_TRUNCATE] + "...", True


def clean_noise(soup: BeautifulSoup) -> None:
    for selector in NOISE_SELECTORS:
        for el in soup.select(selector):
            el.decompose()


def resolve_links(base_url: str, href: str) -> str:
    if not href:
        return ""
    return urljoin(base_url, href)


def derive_label(text: str) -> str:
    words = text.split()
    return " ".join(words[:7]) if words else "Untitled section"


def classify_type(tag_name: str) -> str:
    mapping = {
        "header": "hero",
        "nav": "nav",
        "main": "section",
        "section": "section",
        "footer": "footer",
    }
    return mapping.get(tag_name, "unknown")


def collect_lists(element: Any) -> List[List[str]]:
    lists: List[List[str]] = []
    for ul in element.find_all(["ul", "ol"], recursive=False):
        items = [normalize_text(li.get_text(" ", strip=True)) for li in ul.find_all("li")]
        if items:
            lists.append(items)
    return lists


def parse_sections(html: str, source_url: str) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml", parse_only=SoupStrainer(True))
    clean_noise(soup)

    sections: List[Dict[str, Any]] = []
    landmark_tags = soup.find_all(["header", "nav", "main", "section", "footer"])

    def add_section(el: Any, tag_name: str) -> None:
        raw_html = str(el)
        truncated_html, truncated = truncate_html(raw_html)
        heading_tags = el.find_all(["h1", "h2", "h3"])
        headings = [normalize_text(h.get_text(" ", strip=True)) for h in heading_tags if normalize_text(h.get_text(" ", strip=True))]
        label = headings[0] if headings else derive_label(normalize_text(el.get_text(" ", strip=True))[:80])
        text = normalize_text(el.get_text(" ", strip=True))
        links = []
        for a in el.find_all("a"):
            href = resolve_links(source_url, a.get("href"))
            if href:
                links.append({"text": normalize_text(a.get_text(" ", strip=True)), "href": href})
        images = []
        for img in el.find_all("img"):
            src = resolve_links(source_url, img.get("src"))
            if src:
                images.append({"src": src, "alt": img.get("alt", "")})
        lists = collect_lists(el)
        tables = []
        for table in el.find_all("table"):
            tables.append(normalize_text(table.get_text(" ", strip=True)))

        section = {
            "id": str(uuid.uuid4()),
            "type": classify_type(tag_name),
            "label": label,
            "sourceUrl": source_url,
            "content": {
                "headings": headings,
                "text": text,
                "links": links,
                "images": images,
                "lists": lists,
                "tables": tables,
            },
            "rawHtml": truncated_html,
            "truncated": truncated,
        }
        sections.append(section)

    for el in landmark_tags:
        add_section(el, el.name)

    if not sections:
        body = soup.body or soup
        add_section(body, "section")

    # Ensure sections have meaningful text
    textful = [s for s in sections if len(s["content"]["text"]) > 0]
    return textful or sections


async def scrape(url: str) -> Dict[str, Any]:
    if not validate_url(url):
        return {
            "result": {
                "url": url,
                "scrapedAt": datetime.utcnow().isoformat() + "Z",
                "interactions": {"clicks": [], "scrolls": 0, "pages": []},
                "sections": [],
            },
            "errors": [{"message": "Invalid URL scheme", "phase": "fetch"}],
        }

    errors: List[Dict[str, str]] = []
    interactions = {"clicks": [], "scrolls": 0, "pages": []}
    sections: List[Dict[str, Any]] = []
    final_url = url

    try:
        html, final_url = await fetch_static(url)
        sections = parse_sections(html, final_url)
    except Exception as exc:
        errors.append({"message": str(exc), "phase": "fetch"})

    insufficient = not sections or all(len(s["content"]["text"]) < TEXT_MIN_LEN for s in sections)

    if insufficient:
        try:
            html, final_url, interactions = await fetch_playwright(url)
            sections = parse_sections(html, final_url)
        except Exception as exc:
            errors.append({"message": str(exc), "phase": "render"})

    if not sections:
        errors.append({"message": "Unable to extract content", "phase": "parse"})
        sections = [
            {
                "id": str(uuid.uuid4()),
                "type": "unknown",
                "label": "Fallback",
                "sourceUrl": final_url,
                "content": {
                    "headings": [],
                    "text": "",
                    "links": [],
                    "images": [],
                    "lists": [],
                    "tables": [],
                },
                "rawHtml": "",
                "truncated": False,
            }
        ]

    return {
        "result": {
            "url": url,
            "scrapedAt": datetime.utcnow().isoformat() + "Z",
            "interactions": interactions,
            "sections": sections,
        },
        "errors": errors,
    }

