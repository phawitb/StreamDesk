import asyncio
import json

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
                # Read title from .title sidecar file
                title_file = f.with_suffix(".title")
                title = title_file.read_text(encoding="utf-8").strip() if title_file.exists() else f.stem
                videos.append({
                    "name": title,
                    "file": f.name,
                    "url": f"/media/{f.name}",
                    "size_mb": round(f.stat().st_size / 1e6, 1),
                })
    return videos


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
