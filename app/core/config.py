from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM (Gemini)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Media playback
    use_browser: bool = True
    use_mpv: bool = False

    # Display
    tv_monitor: int = 1

    # Defaults
    default_volume: int = 50
    default_platform: str = "youtube"
    auto_fullscreen: bool = True
    auto_play: bool = True

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    api_token: str = ""

    # Browser
    chromium_path: str = ""

    # Paths
    base_dir: Path = Path(__file__).resolve().parent.parent.parent
    db_path: Path = Path("")
    log_path: Path = Path("")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }

    def model_post_init(self, __context: object) -> None:
        if not self.db_path or str(self.db_path) == ".":
            self.db_path = self.base_dir / "media_controller.db"
        if not self.log_path or str(self.log_path) == ".":
            self.log_path = self.base_dir / "logs" / "system.log"


settings = Settings()
