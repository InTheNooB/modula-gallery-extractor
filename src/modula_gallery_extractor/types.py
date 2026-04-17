from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ExtractedImage:
    url: str
    suggested_filename: str


@dataclass(frozen=True, slots=True)
class DownloadPlan:
    page_url: str
    output_dir: Path
    gallery_slug: str
    image_items: list[ExtractedImage]

