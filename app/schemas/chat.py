from datetime import datetime
from enum import Enum

from pydantic import BaseModel


class Intent(str, Enum):
    OPEN_URL = "OPEN_URL"
    SEARCH_YOUTUBE = "SEARCH_YOUTUBE"
    SEARCH_BILIBILI = "SEARCH_BILIBILI"
    PLAY = "PLAY"
    PAUSE = "PAUSE"
    STOP = "STOP"
    NEXT = "NEXT"
    PREVIOUS = "PREVIOUS"
    RESTART = "RESTART"
    SEEK_FORWARD = "SEEK_FORWARD"
    SEEK_BACKWARD = "SEEK_BACKWARD"
    VOLUME_UP = "VOLUME_UP"
    VOLUME_DOWN = "VOLUME_DOWN"
    MUTE = "MUTE"
    UNMUTE = "UNMUTE"
    FULLSCREEN = "FULLSCREEN"
    EXIT_FULLSCREEN = "EXIT_FULLSCREEN"
    UNKNOWN = "UNKNOWN"


class Platform(str, Enum):
    YOUTUBE = "youtube"
    BILIBILI = "bilibili"
    DIRECT = "direct"
    UNKNOWN = "unknown"


class ChatRequest(BaseModel):
    message: str


class ParsedIntent(BaseModel):
    intent: Intent
    query: str = ""
    url: str = ""
    platform: Platform = Platform.UNKNOWN
    value: int | None = None  # for volume/seek values
    reply: str = ""


class ChatResponse(BaseModel):
    intent: str
    action: str
    status: str
    message: str
    url: str = ""
    platform: str = ""


class ChatMessage(BaseModel):
    id: int
    role: str
    content: str
    intent: str | None = None
    platform: str | None = None
    url: str | None = None
    status: str | None = None
    created_at: datetime | None = None


class MediaStatus(BaseModel):
    playing: bool = False
    title: str = ""
    platform: str = ""
    url: str = ""
    duration: float = 0.0
    position: float = 0.0
    volume: int = 50
    fullscreen: bool = False
    error: str = ""
