import asyncio
import json

from app.core.logging import logger


async def search_youtube(query: str) -> tuple[str, str]:
    """Search YouTube via yt-dlp and return (url, title) of the first result."""
    logger.info("Searching YouTube for: %s", query)

    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp",
            f"ytsearch1:{query}",
            "--dump-json",
            "--no-download",
            "--no-playlist",
            "--quiet",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

        if proc.returncode != 0:
            err = stderr.decode().strip()
            logger.error("yt-dlp YouTube search failed: %s", err)
            return "", ""

        data = json.loads(stdout.decode())
        video_id = data.get("id", "")
        title = data.get("title", "")
        url = f"https://www.youtube.com/watch?v={video_id}" if video_id else ""

        logger.info("YouTube result: %s — %s", title, url)
        return url, title

    except asyncio.TimeoutError:
        logger.error("YouTube search timed out for: %s", query)
        return "", ""
    except Exception as e:
        logger.error("YouTube search error: %s", e)
        return "", ""


async def search_bilibili(query: str) -> tuple[str, str]:
    """Search Bilibili via yt-dlp and return (url, title) of the first result."""
    logger.info("Searching Bilibili for: %s", query)

    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp",
            f"bilisearch1:{query}",
            "--dump-json",
            "--no-download",
            "--no-playlist",
            "--quiet",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

        if proc.returncode != 0:
            err = stderr.decode().strip()
            logger.error("yt-dlp Bilibili search failed: %s", err)
            return "", ""

        data = json.loads(stdout.decode())
        webpage_url = data.get("webpage_url", "")
        title = data.get("title", "")

        logger.info("Bilibili result: %s — %s", title, webpage_url)
        return webpage_url, title

    except asyncio.TimeoutError:
        logger.error("Bilibili search timed out for: %s", query)
        return "", ""
    except Exception as e:
        logger.error("Bilibili search error: %s", e)
        return "", ""
