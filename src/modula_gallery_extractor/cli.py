from __future__ import annotations

import asyncio
import errno
import os
import sys
from pathlib import Path

import httpx
import typer
from rich.console import Console

from .archiver import zip_folder
from .downloader import DownloadSettings, choose_default_user_agent, download_images_to_folder
from .extractor import extract_modula_image_urls_from_html
from .utils import derive_slug_from_url

app = typer.Typer(
    add_completion=False,
    help="Download images from a Modula gallery page into a folder and zip.",
)
_IS_TTY = sys.stdout.isatty()
console = Console(legacy_windows=False) if _IS_TTY else None


@app.command()
def main(
    url: str = typer.Argument(
        ...,
        help="Gallery page URL (e.g. a WordPress page containing a Modula gallery).",
    ),
    output: Path = typer.Option(Path("downloads"), "--output", "-o", help="Output directory."),
    max_concurrency: int = typer.Option(
        12,
        "--max-concurrency",
        help="Max concurrent image downloads.",
    ),
    timeout_seconds: float = typer.Option(
        120.0,
        "--timeout-seconds",
        help="Timeout in seconds for page fetch and image downloads (slow pages are expected).",
    ),
    retries: int = typer.Option(3, "--retries", help="Retries per image."),
    user_agent: str = typer.Option(
        choose_default_user_agent(),
        "--user-agent",
        help="User-Agent header to use.",
    ),
    no_zip: bool = typer.Option(False, "--no-zip", help="Do not create a zip file."),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Extract and print URLs, but do not download.",
    ),
) -> None:
    """
    Extract Modula images from a page URL, download into a folder, and create a zip.
    """

    # --- Validate inputs ---
    if max_concurrency < 1:
        raise typer.BadParameter("--max-concurrency must be >= 1")
    if timeout_seconds <= 0:
        raise typer.BadParameter("--timeout-seconds must be > 0")
    if retries < 0:
        raise typer.BadParameter("--retries must be >= 0")

    gallery_slug = derive_slug_from_url(url)
    output_folder, zip_path = _choose_run_paths(output_dir=output, base_slug=gallery_slug)

    # --- Fetch page HTML (can be slow) ---
    _safe_print(f"Fetching page: {url}")
    html = _fetch_html(url=url, timeout_seconds=timeout_seconds, user_agent=user_agent)

    # --- Extract image URLs ---
    images = extract_modula_image_urls_from_html(html)
    if not images:
        _safe_print("No Modula images found on this page.")
        raise typer.Exit(code=2)

    _safe_print(f"Found {len(images)} images. Output folder: {output_folder}")

    if dry_run:
        for item in images:
            _safe_print(item.url)
        return

    # --- Download ---
    settings = DownloadSettings(
        max_concurrency=max_concurrency,
        timeout_seconds=timeout_seconds,
        retries=retries,
        user_agent=user_agent,
        referer=url,
    )

    downloaded_paths = asyncio.run(
        download_images_to_folder(
            images=images,
            output_folder=output_folder,
            settings=settings,
            dry_run=False,
        )
    )

    ok_count = sum(1 for p in downloaded_paths if p is not None)
    _safe_print(f"Downloaded {ok_count} files to {output_folder}")

    # --- Zip ---
    if not no_zip:
        _safe_print(f"Creating zip (this can take a while): {zip_path}")
        zip_folder(folder_path=output_folder, zip_path=zip_path)
        _safe_print(f"Created zip: {zip_path}")


def _safe_print(message: str) -> None:
    try:
        if console is None:
            typer.echo(message)
            return
        console.print(message)
    except BrokenPipeError:
        _silence_stdout_and_exit()
    except OSError as exc:
        if exc.errno in {errno.EPIPE, errno.EINVAL}:
            _silence_stdout_and_exit()
        raise


def _silence_stdout_and_exit() -> None:
    """
    Avoid noisy 'Exception ignored on flushing sys.stdout' errors on Windows pipes.
    """
    try:
        sys.stdout = open(os.devnull, "w")
    except Exception:
        pass
    raise typer.Exit(code=0) from None


def _choose_run_paths(*, output_dir: Path, base_slug: str) -> tuple[Path, Path]:
    """
    Do not delete anything. Pick the first available run name:
    - <slug>
    - <slug>-1
    - <slug>-2
    ...
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    for run_number in range(0, 10_000):
        suffix = "" if run_number == 0 else f"-{run_number}"
        run_slug = f"{base_slug}{suffix}"
        folder_path = output_dir / run_slug
        zip_path = output_dir / f"{run_slug}.zip"

        if folder_path.exists() or zip_path.exists():
            continue

        return folder_path, zip_path

    raise RuntimeError(f"Unable to find available run name for slug '{base_slug}' in {output_dir}")


def _fetch_html(*, url: str, timeout_seconds: float, user_agent: str) -> str:
    # Some WP pages (and WAF/CDN setups) can take a very long time to stream HTML.
    # `read=None` disables the per-read timeout while still keeping connect/pool/write bounded.
    timeout = httpx.Timeout(
        connect=timeout_seconds,
        read=None,
        write=timeout_seconds,
        pool=timeout_seconds,
    )
    headers = {
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,fr-CH;q=0.8,fr;q=0.7",
    }
    with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                resp = client.get(url)
                resp.raise_for_status()
                return resp.text
            except (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.RemoteProtocolError) as exc:
                last_error = exc
                _safe_print(f"Page fetch timed out, retrying ({attempt + 1}/4)...")
            except httpx.HTTPError as exc:
                last_error = exc
                break

        raise RuntimeError(f"Failed to fetch page HTML: {url} ({last_error})")

