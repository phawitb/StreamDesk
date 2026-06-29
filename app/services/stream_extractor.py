import asyncio
import hashlib
from collections.abc import Callable, Coroutine
from pathlib import Path

from app.core.config import settings
from app.core.logging import logger

MEDIA_DIR = settings.base_dir / "media"
MEDIA_DIR.mkdir(exist_ok=True)

ProgressCallback = Callable[[str], Coroutine]


async def _noop(msg: str) -> None:
    pass


async def extract_stream(
    url: str, on_progress: ProgressCallback | None = None
) -> tuple[str, str]:
    log = on_progress or _noop

    await log("Getting video title...")
    title = await _get_title(url)
    if title:
        await log(f"Title: {title}")

    await log("Trying direct stream URL...")
    direct_url = await _get_direct_url(url)
    if direct_url:
        await log("Direct stream URL found")
        return direct_url, title

    await log("Direct stream not available, downloading video...")
    local_path = await _download_local(url, log)
    if local_path:
        serve_url = f"/media/{local_path.name}"
        await log(f"Download complete ({local_path.stat().st_size / 1e6:.1f} MB)")
        # Save title metadata
        if title:
            meta_path = local_path.with_suffix(".title")
            meta_path.write_text(title, encoding="utf-8")
        return serve_url, title

    await log("Failed to extract stream")
    return "", title


async def _get_title(url: str) -> str:
    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp", "--get-title", "--no-playlist", url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        return stdout.decode().strip() if proc.returncode == 0 else ""
    except Exception:
        return ""


async def _get_direct_url(url: str) -> str:
    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp", "-g",
            "-f", "best[ext=mp4]/best",
            "--no-playlist", url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        if proc.returncode == 0:
            lines = stdout.decode().strip().split("\n")
            if len(lines) == 1 and lines[0]:
                return lines[0]
        return ""
    except Exception:
        return ""


async def _download_local(url: str, log: ProgressCallback) -> Path | None:
    url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
    output_path = MEDIA_DIR / f"{url_hash}.mp4"

    if output_path.exists() and output_path.stat().st_size > 0:
        await log(f"Using cached file: {output_path.name}")
        return output_path

    await log("Starting yt-dlp download (720p)...")
    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp",
            "-f", "bestvideo[height<=720]+bestaudio/best",
            "--merge-output-format", "mp4",
            "--no-playlist",
            "--newline",  # Progress on separate lines
            "-o", str(output_path),
            url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

        # Stream stdout line by line for progress
        assert proc.stdout is not None
        while True:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=300)
            if not line:
                break
            text = line.decode().strip()
            if text:
                # yt-dlp outputs lines like "[download] 45.2% of ~150MiB..."
                if "[download]" in text and "%" in text:
                    await log(text.replace("[download] ", "DL: "))
                elif "[Merger]" in text or "[Merging]" in text or "Merging" in text:
                    await log("Merging video + audio...")
                elif "Destination" in text:
                    await log("Downloading stream...")

        await proc.wait()

        if proc.returncode == 0 and output_path.exists():
            size_mb = output_path.stat().st_size / 1e6
            logger.info("Download complete: %s (%.1f MB)", output_path.name, size_mb)
            return output_path
        else:
            await log("Download failed")
            logger.error("yt-dlp download failed (exit code %d)", proc.returncode or -1)
            return None
    except asyncio.TimeoutError:
        await log("Download timed out")
        logger.error("Download timed out for: %s", url)
        return None
    except Exception as e:
        await log(f"Download error: {e}")
        logger.error("Download error: %s", e)
        return None
