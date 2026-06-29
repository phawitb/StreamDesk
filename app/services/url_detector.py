import re

from app.schemas.chat import Platform

# URL patterns
YOUTUBE_PATTERNS = [
    r"(?:https?://)?(?:www\.)?youtube\.com/watch\?v=[\w-]+",
    r"(?:https?://)?youtu\.be/[\w-]+",
    r"(?:https?://)?(?:www\.)?youtube\.com/shorts/[\w-]+",
    r"(?:https?://)?(?:www\.)?youtube\.com/live/[\w-]+",
]

BILIBILI_PATTERNS = [
    r"(?:https?://)?(?:www\.)?bilibili\.com/video/(?:BV[\w]+|av\d+)",
    r"(?:https?://)?(?:www\.)?bilibili\.tv/\w+/video/\d+",
    r"(?:https?://)?b23\.tv/[\w]+",
]

DIRECT_VIDEO_PATTERNS = [
    r"https?://\S+\.(?:mp4|webm|m3u8|mkv|avi|mov)",
]

GENERIC_URL_PATTERN = r"https?://\S+"


def detect_url(text: str) -> tuple[str, Platform]:
    """Extract URL from text and identify its platform.

    Returns (url, platform) or ("", Platform.UNKNOWN) if no URL found.
    """
    for pattern in YOUTUBE_PATTERNS:
        match = re.search(pattern, text)
        if match:
            return _ensure_scheme(match.group(0)), Platform.YOUTUBE

    for pattern in BILIBILI_PATTERNS:
        match = re.search(pattern, text)
        if match:
            return _ensure_scheme(match.group(0)), Platform.BILIBILI

    for pattern in DIRECT_VIDEO_PATTERNS:
        match = re.search(pattern, text)
        if match:
            return match.group(0), Platform.DIRECT

    # Generic URL (open directly)
    match = re.search(GENERIC_URL_PATTERN, text)
    if match:
        url = match.group(0)
        if "youtube.com" in url or "youtu.be" in url:
            return url, Platform.YOUTUBE
        if "bilibili.com" in url or "bilibili.tv" in url or "b23.tv" in url:
            return url, Platform.BILIBILI
        return url, Platform.DIRECT

    return "", Platform.UNKNOWN


def _ensure_scheme(url: str) -> str:
    if not url.startswith("http"):
        return "https://" + url
    return url
