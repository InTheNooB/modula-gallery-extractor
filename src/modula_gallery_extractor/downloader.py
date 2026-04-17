from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

import httpx
from rich.progress import BarColumn, Progress, TaskID, TextColumn, TimeRemainingColumn

from .types import ExtractedImage
from .utils import unique_path


@dataclass(frozen=True, slots=True)
class DownloadSettings:
    max_concurrency: int
    timeout_seconds: float
    retries: int
    user_agent: str
    referer: str | None


async def download_images_to_folder(
    *,
    images: list[ExtractedImage],
    output_folder: Path,
    settings: DownloadSettings,
    dry_run: bool,
) -> list[Path]:
    if not images:
        return []

    output_folder.mkdir(parents=True, exist_ok=True)

    if dry_run:
        return [output_folder / img.suggested_filename for img in images]

    # --- Configure HTTP client ---
    timeout = httpx.Timeout(
        connect=settings.timeout_seconds,
        read=settings.timeout_seconds,
        write=settings.timeout_seconds,
        pool=settings.timeout_seconds,
    )

    headers = _default_http_headers(user_agent=settings.user_agent, referer=settings.referer)

    # --- Download concurrently ---
    semaphore = asyncio.Semaphore(max(1, settings.max_concurrency))
    downloaded_paths: list[Path] = []

    progress = Progress(
        TextColumn("[bold]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeRemainingColumn(),
        transient=True,
    )

    async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
        with progress:
            task_id = progress.add_task("Downloading", total=len(images))
            results = await _gather_with_progress(
                client=client,
                semaphore=semaphore,
                images=images,
                output_folder=output_folder,
                settings=settings,
                progress=progress,
                task_id=task_id,
            )

    downloaded_paths.extend([p for p in results if p is not None])
    return downloaded_paths


async def _gather_with_progress(
    *,
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    images: list[ExtractedImage],
    output_folder: Path,
    settings: DownloadSettings,
    progress: Progress,
    task_id: TaskID,
) -> list[Path | None]:
    coros = [
        _download_one(
            client=client,
            semaphore=semaphore,
            image=image,
            output_folder=output_folder,
            retries=settings.retries,
            progress=progress,
            task_id=task_id,
        )
        for image in images
    ]
    return await asyncio.gather(*coros)


async def _download_one(
    *,
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    image: ExtractedImage,
    output_folder: Path,
    retries: int,
    progress: Progress,
    task_id: TaskID,
) -> Path | None:
    async with semaphore:
        target_path = unique_path(output_folder / image.suggested_filename)

        # --- Attempt with retries ---
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                await _download_stream_to_file(
                    client=client,
                    url=image.url,
                    target_path=target_path,
                )
                progress.advance(task_id, 1)
                return target_path
            except Exception as exc:
                last_error = exc
                await asyncio.sleep(min(2**attempt, 10))

        progress.advance(task_id, 1)
        progress.console.print(f"[yellow]Failed[/yellow] {image.url} ({last_error})")
        return None


async def _download_stream_to_file(
    *,
    client: httpx.AsyncClient,
    url: str,
    target_path: Path,
) -> None:
    resp = await client.get(url)
    resp.raise_for_status()

    # --- Write file ---
    with target_path.open("wb") as f:
        f.write(resp.content)


def choose_default_user_agent() -> str:
    # Browser-like UA to avoid basic anti-bot 403 rules.
    return (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    )


def _default_http_headers(*, user_agent: str, referer: str | None) -> dict[str, str]:
    headers: dict[str, str] = {
        "User-Agent": user_agent,
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9,fr-CH;q=0.8,fr;q=0.7",
    }
    if referer:
        headers["Referer"] = referer
    return headers

