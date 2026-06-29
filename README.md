# StreamDesk

AI-powered TV media controller. Send messages through a web chat interface and the AI automatically opens the requested media in fullscreen on your TV.

## Architecture

```
Web Browser (Chat UI)
        │
        ▼
   FastAPI Backend
        │
        ▼
  Intent Parser (Gemini LLM)
        │
        ▼
   Media Controller
        │
        ▼
  Chromium (Playwright)
        │
        ▼
     HDMI → TV
```

## Setup

### Prerequisites

- Python 3.12+
- yt-dlp (`pip install yt-dlp` or `brew install yt-dlp`)
- Chromium (installed automatically by Playwright)

### Installation

```bash
# Clone and enter directory
cd StreamDesk

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium

# Configure
cp .env.example .env  # Edit with your Gemini API key
```

### Configuration (.env)

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | — | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model to use |
| `USE_BROWSER` | `true` | Use Playwright/Chromium for playback |
| `USE_MPV` | `false` | Use mpv player instead |
| `TV_MONITOR` | `1` | Target display index |
| `DEFAULT_VOLUME` | `50` | Initial volume percentage |
| `AUTO_FULLSCREEN` | `true` | Auto-enter fullscreen on playback |
| `HOST` | `127.0.0.1` | Server bind address |
| `PORT` | `8000` | Server port |

## Running

```bash
python run.py
```

Open `http://localhost:8000` in your phone or any browser.

## API

### POST /chat

```json
{
  "message": "Play Interstellar trailer"
}
```

Response:
```json
{
  "intent": "SEARCH_YOUTUBE",
  "action": "OPEN_VIDEO",
  "status": "success",
  "message": "Now playing: Interstellar trailer",
  "url": "https://youtube.com/watch?v=...",
  "platform": "youtube"
}
```

### GET /status

Returns current playback status (playing, title, volume, etc.)

### GET /history

Returns chat message history.

### GET /health

Returns `{"status": "ok"}`.

### WebSocket /ws

Pushes live playback status updates to connected clients.

## Supported Commands

**Playback:** play, pause, stop, restart, next, previous

**Search:** "Play [query]", "Open [query]", "Search [query]"

**URLs:** Paste any YouTube, Bilibili, or direct video URL

**Volume:** volume up, volume down, mute, unmute, "volume 30%"

**Seek:** seek forward, seek backward, "skip 30 seconds"

**Fullscreen:** go fullscreen, exit fullscreen

## Testing

```bash
pytest tests/ -v
```

## Project Structure

```
app/
├── api/routes.py          # FastAPI endpoints
├── controllers/browser.py # Playwright browser control
├── core/config.py         # Settings via .env
├── core/logging.py        # Logging setup
├── models/database.py     # SQLite schema
├── schemas/chat.py        # Pydantic models
├── services/
│   ├── chat_store.py      # Chat history persistence
│   ├── intent_parser.py   # Gemini LLM intent classification
│   ├── media_service.py   # Orchestrates playback
│   ├── search.py          # YouTube/Bilibili search via yt-dlp
│   └── url_detector.py    # URL pattern detection
├── static/                # CSS/JS assets
└── templates/index.html   # Chat UI
```
