from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def derive_slug_from_url(page_url: str) -> str:
    parsed = urlparse(page_url)
    path = (parsed.path or "").strip("/")
    if not path:
        return "gallery"

    last_segment = path.split("/")[-1].strip()
    if not last_segment:
        return "gallery"

    cleaned = _SLUG_RE.sub("-", last_segment).strip("-").lower()
    return cleaned or "gallery"


def safe_filename(candidate: str) -> str:
    candidate = candidate.strip().replace("\\", "_").replace("/", "_")
    candidate = _SLUG_RE.sub("-", candidate).strip("-")
    return candidate or "image"


def unique_path(target_path: Path) -> Path:
    if not target_path.exists():
        return target_path

    stem = target_path.stem
    suffix = target_path.suffix

    for idx in range(2, 10_000):
        candidate = target_path.with_name(f"{stem}__{idx}{suffix}")
        if not candidate.exists():
            return candidate

    msg = f"Unable to find unique filename for: {target_path}"
    raise RuntimeError(msg)

