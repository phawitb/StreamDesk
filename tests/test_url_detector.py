from app.schemas.chat import Platform
from app.services.url_detector import detect_url


def test_youtube_full_url():
    url, platform = detect_url("Open this https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert platform == Platform.YOUTUBE
    assert "dQw4w9WgXcQ" in url


def test_youtube_short_url():
    url, platform = detect_url("https://youtu.be/dQw4w9WgXcQ")
    assert platform == Platform.YOUTUBE
    assert "dQw4w9WgXcQ" in url


def test_bilibili_url():
    url, platform = detect_url("Open this https://www.bilibili.com/video/BV1xx411c7mD")
    assert platform == Platform.BILIBILI
    assert "BV1xx411c7mD" in url


def test_direct_mp4_url():
    url, platform = detect_url("Play https://example.com/video.mp4")
    assert platform == Platform.DIRECT
    assert url == "https://example.com/video.mp4"


def test_direct_m3u8_url():
    url, platform = detect_url("https://stream.example.com/live.m3u8")
    assert platform == Platform.DIRECT
    assert "m3u8" in url


def test_no_url():
    url, platform = detect_url("Play Interstellar trailer")
    assert url == ""
    assert platform == Platform.UNKNOWN


def test_generic_url():
    url, platform = detect_url("Open https://example.com/page")
    assert platform == Platform.DIRECT
    assert url == "https://example.com/page"


def test_youtube_without_scheme():
    url, platform = detect_url("youtube.com/watch?v=abc123")
    assert platform == Platform.YOUTUBE
    assert url.startswith("https://")


def test_youtube_shorts():
    url, platform = detect_url("https://www.youtube.com/shorts/abc123")
    assert platform == Platform.YOUTUBE
    assert "shorts" in url


def test_plain_text_no_url():
    url, platform = detect_url("increase volume")
    assert url == ""
    assert platform == Platform.UNKNOWN
