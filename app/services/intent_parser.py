import json

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.logging import logger
from app.schemas.chat import Intent, ParsedIntent, Platform
from app.services.url_detector import detect_url

SYSTEM_PROMPT = """You are a media controller AI. Classify the user's intent into exactly one of these categories:

OPEN_URL - User provides a specific URL to open
SEARCH_YOUTUBE - User wants to find/play something (default search platform)
SEARCH_BILIBILI - User explicitly mentions Bilibili or Chinese content
PLAY - Resume playback
PAUSE - Pause playback
STOP - Stop playback completely
NEXT - Next track/video
PREVIOUS - Previous track/video
RESTART - Restart current video from beginning
SEEK_FORWARD - Skip forward (default 10s)
SEEK_BACKWARD - Skip backward (default 10s)
VOLUME_UP - Increase volume
VOLUME_DOWN - Decrease volume
MUTE - Mute audio
UNMUTE - Unmute audio
FULLSCREEN - Enter fullscreen
EXIT_FULLSCREEN - Exit fullscreen

Respond in JSON only:
{
  "intent": "INTENT_NAME",
  "query": "search query if searching, empty otherwise",
  "platform": "youtube|bilibili|direct|unknown",
  "value": null or integer (seconds for seek, percentage for volume),
  "reply": "brief friendly response to the user"
}

Rules:
- If the message contains a URL, intent is OPEN_URL. Never search when a URL is given.
- "Play X" or "Open X" where X is not a URL means SEARCH_YOUTUBE unless Bilibili is mentioned.
- For volume commands with a specific number, set value to that number.
- For seek commands, extract the seconds value.
- Always include a short, friendly reply."""

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


async def parse_intent(message: str) -> ParsedIntent:
    """Parse user message into a structured intent.

    First checks for URLs (no LLM needed), then falls back to LLM classification.
    """
    # Fast path: URL detection without LLM
    url, platform = detect_url(message)
    if url:
        logger.info("URL detected directly: %s (%s)", url, platform.value)
        return ParsedIntent(
            intent=Intent.OPEN_URL,
            url=url,
            platform=platform,
            reply=f"Opening {platform.value} video...",
        )

    # Gemini classification
    try:
        client = _get_client()
        response = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=message,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.1,
                max_output_tokens=300,
                response_mime_type="application/json",
            ),
        )

        raw = response.text or "{}"
        data = json.loads(raw)
        logger.info("Gemini parsed intent: %s", data)

        intent_str = data.get("intent", "UNKNOWN").upper()
        try:
            intent = Intent(intent_str)
        except ValueError:
            intent = Intent.UNKNOWN

        platform_str = data.get("platform", "unknown").lower()
        try:
            plat = Platform(platform_str)
        except ValueError:
            plat = Platform.UNKNOWN

        return ParsedIntent(
            intent=intent,
            query=data.get("query", ""),
            url=data.get("url", ""),
            platform=plat,
            value=data.get("value"),
            reply=data.get("reply", ""),
        )

    except Exception as e:
        logger.error("Intent parsing failed: %s", e)
        # Fallback: treat as YouTube search
        return ParsedIntent(
            intent=Intent.SEARCH_YOUTUBE,
            query=message,
            platform=Platform.YOUTUBE,
            reply=f"Searching YouTube for: {message}",
        )
