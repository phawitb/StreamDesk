import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.responses import StreamingResponse

from app.core.config import settings
from app.core.logging import logger
from app.schemas.chat import ChatRequest
from app.services.chat_store import get_history, save_message
from app.services.intent_parser import parse_intent
from app.services.media_service import MediaService

router = APIRouter()

templates = Jinja2Templates(directory=str(settings.base_dir / "app" / "templates"))

# Shared media service instance
media_service = MediaService()

# Connected WebSocket clients (chat UI status listeners)
_ws_clients: set[WebSocket] = set()


# ── Pages ──

@router.get("/", response_class=HTMLResponse)
async def index(request: Request):
    history = await get_history()
    return templates.TemplateResponse(
        request,
        "index.html",
        {"messages": history, "status": media_service.status},
    )


@router.get("/monitor", response_class=HTMLResponse)
async def monitor(request: Request):
    return templates.TemplateResponse(request, "monitor.html")


# ── API ──

@router.post("/chat")
async def chat(body: ChatRequest):
    """Chat endpoint with SSE streaming for real-time progress logs."""
    message = body.message.strip()
    if not message:
        return {"status": "error", "message": "Empty message"}

    logger.info("User message: %s", message)

    async def event_stream():
        log_queue: asyncio.Queue[str] = asyncio.Queue()

        async def on_progress(msg: str) -> None:
            await log_queue.put(msg)

        # Save user message
        await save_message(role="user", content=message)
        yield _sse("log", "Parsing intent...")

        # Parse intent
        parsed = await parse_intent(message)
        yield _sse("log", f"Intent: {parsed.intent.value}")
        if parsed.query:
            yield _sse("log", f"Query: {parsed.query}")
        if parsed.url:
            yield _sse("log", f"URL: {parsed.url}")

        # Execute with progress streaming
        # Run execute in background task, drain log_queue in foreground
        result_holder: list = []
        error_holder: list = []

        async def run_execute():
            try:
                result = await media_service.execute(parsed, on_progress=on_progress)
                result_holder.append(result)
            except Exception as e:
                error_holder.append(e)
            finally:
                await log_queue.put(None)  # Signal done

        task = asyncio.create_task(run_execute())

        # Stream logs as they arrive
        while True:
            msg = await log_queue.get()
            if msg is None:
                break
            yield _sse("log", msg)

        await task

        if error_holder:
            yield _sse("error", str(error_holder[0]))
            return

        result = result_holder[0]

        # Save assistant reply
        await save_message(
            role="assistant",
            content=result.message,
            intent=result.intent,
            platform=result.platform,
            url=result.url,
            status=result.status,
        )

        # Push status update
        await _broadcast_status()

        # Final result
        yield _sse("result", json.dumps(result.model_dump()))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


@router.get("/videos")
async def list_videos():
    """List downloaded videos in /media/."""
    media_dir = settings.base_dir / "media"
    videos = []
    if media_dir.exists():
        for f in sorted(media_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.suffix in (".mp4", ".webm", ".mkv"):
                title_file = f.with_suffix(".title")
                title = title_file.read_text(encoding="utf-8").strip() if title_file.exists() else f.stem
                videos.append({
                    "name": title,
                    "file": f.name,
                    "url": f"/media/{f.name}",
                    "size_mb": round(f.stat().st_size / 1e6, 1),
                })
    return videos


async def _ensure_thumbnail(video_path: Path) -> str:
    """Generate a thumbnail .jpg from a video if it doesn't exist yet. Returns serve URL or ''."""
    thumb_path = video_path.with_suffix(".jpg")
    if thumb_path.exists():
        return f"/media/{thumb_path.name}"
    if not video_path.exists():
        return ""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-i", str(video_path),
            "-ss", "00:00:01", "-vframes", "1",
            "-vf", "scale=320:-1",
            "-q:v", "5",
            str(thumb_path),
            "-y",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.wait(), timeout=10)
        if thumb_path.exists():
            return f"/media/{thumb_path.name}"
    except Exception as e:
        logger.warning("Thumbnail generation failed for %s: %s", video_path.name, e)
    return ""


def _local_file_info(fpath: Path, url: str) -> dict:
    """Build info dict for a local media file."""
    title_file = fpath.with_suffix(".title")
    title = title_file.read_text(encoding="utf-8").strip() if title_file.exists() else fpath.stem
    return {"title": title, "url": url, "platform": "local", "thumbnail": "", "fpath": fpath}


@router.get("/recent")
async def recent_plays():
    """Recently played items (YouTube links + local files), deduped."""
    import re
    from app.models.database import get_db

    db = await get_db()
    cursor = await db.execute(
        """SELECT content, url, platform, created_at
           FROM chat_messages
           WHERE role = 'assistant' AND url IS NOT NULL AND url != ''
           ORDER BY id DESC LIMIT 30"""
    )
    rows = await cursor.fetchall()

    seen = set()
    items = []
    for row in rows:
        url = row["url"]
        if url in seen:
            continue
        seen.add(url)

        title = row["content"] or url
        for prefix in ("Now playing: ", "Opening youtube video...", "Opening bilibili video...", "Opening video..."):
            if title.startswith(prefix) or title == prefix:
                title = title.replace(prefix, "").strip() or url

        platform = row["platform"] or ""
        thumbnail = ""

        # YouTube thumbnail
        m = re.search(r'(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/|youtube\.com/live/)([\w-]+)', url)
        if m:
            yt_id = m.group(1)
            thumbnail = f"https://img.youtube.com/vi/{yt_id}/mqdefault.jpg"
            platform = platform or "youtube"
            if title.startswith("http") or title.startswith("/"):
                title = f"YouTube: {yt_id}"

        # Local file
        if url.startswith("/media/"):
            platform = platform or "local"
            fname = url.split("/")[-1]
            fpath = settings.base_dir / "media" / fname
            info = _local_file_info(fpath, url)
            title = info["title"] if (title.startswith("/") or title.startswith("http")) else title
            thumbnail = await _ensure_thumbnail(fpath)

        items.append({
            "title": title,
            "url": url,
            "platform": platform,
            "thumbnail": thumbnail,
            "time": row["created_at"],
        })

    # Also add local files not yet in history
    media_dir = settings.base_dir / "media"
    if media_dir.exists():
        for f in sorted(media_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.suffix in (".mp4", ".webm", ".mkv"):
                furl = f"/media/{f.name}"
                if furl not in seen:
                    seen.add(furl)
                    info = _local_file_info(f, furl)
                    info["thumbnail"] = await _ensure_thumbnail(f)
                    del info["fpath"]
                    info["time"] = ""
                    items.append(info)

    return items[:20]


@router.post("/command")
async def send_command(body: dict):
    """Send a direct command to the monitor page."""
    if not media_service.browser.connected:
        return {"status": "error", "message": "No monitor connected"}
    try:
        await media_service.browser._send(body)
        # Update local status for relevant commands
        action = body.get("action", "")
        if action == "OPEN_URL":
            media_service.browser._status.playing = True
            media_service.browser._status.url = body.get("url", "")
            media_service.browser._status.title = body.get("title", "")
            media_service.browser._status.platform = body.get("platform", "")
        elif action == "PLAY":
            media_service.browser._status.playing = True
        elif action == "PAUSE":
            media_service.browser._status.playing = False
        elif action == "STOP":
            from app.schemas.chat import MediaStatus
            media_service.browser._status = MediaStatus(volume=media_service.browser._status.volume)
        await _broadcast_status()
        return {"status": "ok"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/status")
async def status():
    data = media_service.status.model_dump()
    data["monitor_connected"] = media_service.browser.connected
    return data


@router.get("/history")
async def history():
    messages = await get_history()
    return [m.model_dump() for m in messages]


@router.get("/health")
async def health():
    return {"status": "ok", "monitor_connected": media_service.browser.connected}


# ── WebSocket: Monitor (TV) ──

@router.websocket("/ws/monitor")
async def ws_monitor(ws: WebSocket):
    await ws.accept()
    await media_service.browser.register_monitor(ws)
    await _broadcast_status()

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
                if data.get("type") == "status":
                    media_service.browser.update_status_from_monitor(data)
                    await _broadcast_status()
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        pass
    finally:
        await media_service.browser.unregister_monitor()
        await _broadcast_status()


# ── WebSocket: Chat UI status ──

@router.websocket("/ws")
async def ws_chat_status(ws: WebSocket):
    await ws.accept()
    _ws_clients.add(ws)
    logger.info("Chat UI client connected (%d total)", len(_ws_clients))

    try:
        data = media_service.status.model_dump()
        data["monitor_connected"] = media_service.browser.connected
        await ws.send_text(json.dumps(data))

        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _ws_clients.discard(ws)
        logger.info("Chat UI client disconnected (%d remaining)", len(_ws_clients))


async def _broadcast_status() -> None:
    if not _ws_clients:
        return

    data = media_service.status.model_dump()
    data["monitor_connected"] = media_service.browser.connected
    payload = json.dumps(data)
    disconnected = set()

    for ws in _ws_clients:
        try:
            await ws.send_text(payload)
        except Exception:
            disconnected.add(ws)

    _ws_clients.difference_update(disconnected)
