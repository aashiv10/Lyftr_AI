from typing import Dict

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, HttpUrl

from .scraper import scrape

app = FastAPI(title="Lyftr AI Universal Scraper", version="0.1.0")

templates = Jinja2Templates(directory="templates")


class ScrapeRequest(BaseModel):
    url: HttpUrl


@app.get("/healthz")
async def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/scrape")
async def scrape_endpoint(payload: ScrapeRequest):
    try:
        result = await scrape(str(payload.url))
        if not result["result"]["sections"]:
            raise HTTPException(status_code=500, detail="No sections found")
        return JSONResponse(result)
    except HTTPException:
        raise
    except Exception as exc:
        return JSONResponse(
            {
                "result": {
                    "url": str(payload.url),
                    "scrapedAt": None,
                    "interactions": {"clicks": [], "scrolls": 0, "pages": []},
                    "sections": [],
                },
                "errors": [{"message": str(exc), "phase": "parse"}],
            }
        )

