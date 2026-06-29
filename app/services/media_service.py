import asyncio
import time
from collections.abc import AsyncGenerator, Callable, Coroutine

from app.controllers.browser import BrowserController
from app.core.logging import logger
from app.schemas.chat import ChatResponse, Intent, MediaStatus, ParsedIntent, Platform
from app.services.search import search_bilibili, search_youtube
from app.services.stream_extractor import extract_stream

# Type for progress callback: async function that takes a log message
ProgressCallback = Callable[[str], Coroutine]


class MediaService:
    """Orchestrates intent execution across browser/mpv controllers."""

    def __init__(self) -> None:
        self.browser = BrowserController()

    @property
    def status(self) -> MediaStatus:
        return self.browser.status

    async def execute(
        self, parsed: ParsedIntent, on_progress: ProgressCallback | None = None
    ) -> ChatResponse:
        start = time.monotonic()

        async def log(msg: str) -> None:
            logger.info(msg)
            if on_progress:
                await on_progress(msg)

        try:
            result = await self._dispatch(parsed, log)
            elapsed = time.monotonic() - start
            await log(f"Done in {elapsed:.1f}s")
            return result

        except Exception as e:
            logger.error("Execution failed for %s: %s", parsed.intent.value, e)
            await log(f"Error: {e}")
            return ChatResponse(
                intent=parsed.intent.value,
                action="ERROR",
                status="error",
                message=f"Failed: {e}",
            )

    async def _dispatch(self, parsed: ParsedIntent, log: ProgressCallback) -> ChatResponse:
        intent = parsed.intent

        if intent == Intent.OPEN_URL:
            return await self._open_url(parsed, log)
        elif intent == Intent.SEARCH_YOUTUBE:
            return await self._search_and_play(parsed, Platform.YOUTUBE, log)
        elif intent == Intent.SEARCH_BILIBILI:
            return await self._search_and_play(parsed, Platform.BILIBILI, log)
        elif intent == Intent.PLAY:
            await log("Resuming playback...")
            await self.browser.play()
            return self._ok(parsed, "RESUME", "Resumed playback")
        elif intent == Intent.PAUSE:
            await log("Pausing...")
            await self.browser.pause()
            return self._ok(parsed, "PAUSE", "Paused playback")
        elif intent == Intent.STOP:
            await log("Stopping playback...")
            await self.browser.stop()
            return self._ok(parsed, "STOP", "Stopped playback")
        elif intent == Intent.RESTART:
            await log("Restarting from beginning...")
            await self.browser.restart()
            return self._ok(parsed, "RESTART", "Restarted from beginning")
        elif intent == Intent.SEEK_FORWARD:
            seconds = parsed.value or 10
            await log(f"Seeking forward {seconds}s...")
            await self.browser.seek_forward(seconds)
            return self._ok(parsed, "SEEK_FORWARD", f"Skipped forward {seconds}s")
        elif intent == Intent.SEEK_BACKWARD:
            seconds = parsed.value or 10
            await log(f"Seeking backward {seconds}s...")
            await self.browser.seek_backward(seconds)
            return self._ok(parsed, "SEEK_BACKWARD", f"Skipped backward {seconds}s")
        elif intent == Intent.VOLUME_UP:
            amount = parsed.value or 10
            await log(f"Volume up +{amount}...")
            await self.browser.volume_up(amount)
            return self._ok(parsed, "VOLUME_UP", f"Volume increased to {self.browser.status.volume}%")
        elif intent == Intent.VOLUME_DOWN:
            amount = parsed.value or 10
            await log(f"Volume down -{amount}...")
            await self.browser.volume_down(amount)
            return self._ok(parsed, "VOLUME_DOWN", f"Volume decreased to {self.browser.status.volume}%")
        elif intent == Intent.MUTE:
            await log("Muting...")
            await self.browser.mute()
            return self._ok(parsed, "MUTE", "Muted")
        elif intent == Intent.UNMUTE:
            await log("Unmuting...")
            await self.browser.unmute()
            return self._ok(parsed, "UNMUTE", "Unmuted")
        elif intent == Intent.FULLSCREEN:
            await log("Entering fullscreen...")
            await self.browser.fullscreen()
            return self._ok(parsed, "FULLSCREEN", "Entered fullscreen")
        elif intent == Intent.EXIT_FULLSCREEN:
            await log("Exiting fullscreen...")
            await self.browser.exit_fullscreen()
            return self._ok(parsed, "EXIT_FULLSCREEN", "Exited fullscreen")
        else:
            return ChatResponse(
                intent=parsed.intent.value,
                action="UNKNOWN",
                status="error",
                message="I didn't understand that command.",
            )

    async def _open_url(self, parsed: ParsedIntent, log: ProgressCallback) -> ChatResponse:
        url = parsed.url
        title = ""
        platform = parsed.platform.value

        if self._needs_extraction(url):
            await log(f"Extracting stream from {url}...")
            stream_url, title = await extract_stream(url, on_progress=log)
            if not stream_url:
                return ChatResponse(
                    intent=parsed.intent.value,
                    action="ERROR",
                    status="error",
                    message=f"Could not extract video from: {url}",
                )
            url = stream_url
            await log(f"Stream ready: {title or url}")
        else:
            # Try to get title for YouTube and other URLs
            from app.services.stream_extractor import _get_title
            await log("Getting video title...")
            title = await _get_title(parsed.url)
            if title:
                await log(f"Title: {title}")

        await log(f"Sending to monitor...")
        await self.browser.open_url(url, title=title, platform=platform)
        return ChatResponse(
            intent=parsed.intent.value,
            action="OPEN_VIDEO",
            status="success",
            message=parsed.reply or f"Now playing: {title or url}",
            url=url,
            platform=platform,
        )

    @staticmethod
    def _needs_extraction(url: str) -> bool:
        return "bilibili.tv" in url

    async def _search_and_play(
        self, parsed: ParsedIntent, platform: Platform, log: ProgressCallback
    ) -> ChatResponse:
        query = parsed.query or ""
        if not query:
            return ChatResponse(
                intent=parsed.intent.value,
                action="ERROR",
                status="error",
                message="No search query provided.",
            )

        await log(f"Searching {platform.value} for: {query}...")

        if platform == Platform.BILIBILI:
            url, title = await search_bilibili(query)
        else:
            url, title = await search_youtube(query)

        if not url:
            await log("No results found")
            return ChatResponse(
                intent=parsed.intent.value,
                action="NOT_FOUND",
                status="error",
                message=f"No results found for: {query}",
            )

        await log(f"Found: {title}")
        await log(f"Opening: {url}")
        await self.browser.open_url(url, title=title, platform=platform.value)

        return ChatResponse(
            intent=parsed.intent.value,
            action="OPEN_VIDEO",
            status="success",
            message=parsed.reply or f"Now playing: {title}",
            url=url,
            platform=platform.value,
        )

    def _ok(self, parsed: ParsedIntent, action: str, message: str) -> ChatResponse:
        return ChatResponse(
            intent=parsed.intent.value,
            action=action,
            status="success",
            message=parsed.reply or message,
        )

    async def close(self) -> None:
        await self.browser.close()
