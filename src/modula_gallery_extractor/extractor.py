from __future__ import annotations

from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .types import ExtractedImage
from .utils import safe_filename


def extract_modula_image_urls_from_html(html: str) -> list[ExtractedImage]:
    """
    Extract Modula image URLs from HTML.

    Strategy (in priority order):
    - `img[data-full]` (full-res original image)
    - `img[data-src]` (lazy thumbnail)
    - `img[src]` (thumbnail)
    """
    if not html.strip():
        return []

    soup = BeautifulSoup(html, "html.parser")

    # Find Modula containers first (keeps scope tight if page is large).
    modula_containers = soup.select("div.modula-items")
    if not modula_containers:
        modula_containers = [soup]

    extracted: list[ExtractedImage] = []
    seen_urls: set[str] = set()

    # --- Collect candidate images ---
    for container in modula_containers:
        for img in container.select("img"):
            url = (
                (img.get("data-full") or "").strip()
                or (img.get("data-src") or "").strip()
                or (img.get("src") or "").strip()
            )
            if not url:
                continue
            if url in seen_urls:
                continue

            suggested = _suggest_filename_from_url(url)
            extracted.append(ExtractedImage(url=url, suggested_filename=suggested))
            seen_urls.add(url)

    return extracted


def _suggest_filename_from_url(url: str) -> str:
    parsed = urlparse(url)
    name = (parsed.path.split("/")[-1] or "").strip()
    if not name:
        return "image"
    return safe_filename(name)

