import asyncio
import json

from fastapi import WebSocket

from app.core.config import settings
from app.core.logging import logger
from app.schemas.chat import MediaStatus


class BrowserController:
    """Sends commands to the monitor page on the TV via WebSocket."""

    def __init__(self) -> None:
        self._monitor: WebSocket | None = None
        self._status = MediaStatus(volume=settings.default_volume)

    @property
    def status(self) -> MediaStatus:
        return self._status

    @property
    def connected(self) -> bool:
        return self._monitor is not None

    async def register_monitor(self, ws: WebSocket) -> None:
        self._monitor = ws
        logger.info("Monitor connected")

    async def unregister_monitor(self) -> None:
        self._monitor = None
        logger.info("Monitor disconnected")

    async def _send(self, command: dict) -> None:
        if not self._monitor:
            logger.warning("No monitor connected, command dropped: %s", command)
            raise RuntimeError("No TV monitor connected. Open /monitor on the TV first.")
        try:
            await self._monitor.send_text(json.dumps(command))
        except Exception as e:
            logger.error("Failed to send to monitor: %s", e)
            self._monitor = None
            raise RuntimeError("Lost connection to TV monitor.") from e

    def update_status_from_monitor(self, data: dict) -> None:
        """Update internal status from monitor's status report."""
        self._status.playing = data.get("playing", False)
        if data.get("url"):
            self._status.url = data["url"]
        if data.get("title"):
            self._status.title = data["title"]
        self._status.volume = data.get("volume", self._status.volume)
        self._status.fullscreen = data.get("fullscreen", False)
        self._status.duration = data.get("duration", 0.0)
        self._status.position = data.get("position", 0.0)

    async def open_url(self, url: str, title: str = "", platform: str = "") -> None:
        logger.info("Opening URL on monitor: %s", url)
        await self._send({
            "action": "OPEN_URL",
            "url": url,
            "title": title,
            "platform": platform,
        })
        self._status.playing = True
        self._status.title = title
        self._status.url = url
        self._status.platform = platform
        self._status.fullscreen = settings.auto_fullscreen
        self._status.error = ""

    async def play(self) -> None:
        await self._send({"action": "PLAY"})
        self._status.playing = True

    async def pause(self) -> None:
        await self._send({"action": "PAUSE"})
        self._status.playing = False

    async def stop(self) -> None:
        await self._send({"action": "STOP"})
        self._status = MediaStatus(volume=self._status.volume)

    async def seek_forward(self, seconds: int = 10) -> None:
        await self._send({"action": "SEEK_FORWARD", "value": seconds})

    async def seek_backward(self, seconds: int = 10) -> None:
        await self._send({"action": "SEEK_BACKWARD", "value": seconds})

    async def volume_up(self, amount: int = 10) -> None:
        await self._send({"action": "VOLUME_UP", "value": amount})
        self._status.volume = min(100, self._status.volume + amount)

    async def volume_down(self, amount: int = 10) -> None:
        await self._send({"action": "VOLUME_DOWN", "value": amount})
        self._status.volume = max(0, self._status.volume - amount)

    async def mute(self) -> None:
        await self._send({"action": "MUTE"})
        self._status.volume = 0

    async def unmute(self) -> None:
        await self._send({"action": "UNMUTE"})
        self._status.volume = settings.default_volume

    async def fullscreen(self) -> None:
        await self._send({"action": "FULLSCREEN"})
        self._status.fullscreen = True

    async def exit_fullscreen(self) -> None:
        await self._send({"action": "EXIT_FULLSCREEN"})
        self._status.fullscreen = False

    async def restart(self) -> None:
        await self._send({"action": "RESTART"})
        self._status.playing = True

    async def close(self) -> None:
        self._monitor = None
        self._status = MediaStatus(volume=settings.default_volume)
