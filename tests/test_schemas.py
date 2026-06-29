from app.schemas.chat import ChatRequest, Intent, MediaStatus, ParsedIntent, Platform


def test_intent_enum_values():
    assert Intent.OPEN_URL.value == "OPEN_URL"
    assert Intent.SEARCH_YOUTUBE.value == "SEARCH_YOUTUBE"
    assert Intent.PAUSE.value == "PAUSE"


def test_platform_enum_values():
    assert Platform.YOUTUBE.value == "youtube"
    assert Platform.BILIBILI.value == "bilibili"


def test_chat_request():
    req = ChatRequest(message="Play something")
    assert req.message == "Play something"


def test_parsed_intent_defaults():
    p = ParsedIntent(intent=Intent.PLAY)
    assert p.query == ""
    assert p.url == ""
    assert p.platform == Platform.UNKNOWN
    assert p.value is None


def test_media_status_defaults():
    s = MediaStatus()
    assert s.playing is False
    assert s.volume == 50
    assert s.fullscreen is False
