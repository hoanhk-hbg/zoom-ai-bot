"""Cấu hình ứng dụng, đọc từ biến môi trường hoặc file .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


class Settings(BaseSettings):
    """Toàn bộ cấu hình runtime của backend + bot."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Ứng dụng
    APP_NAME: str = "Zoom AI Bot"
    LOG_LEVEL: str = "INFO"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DATA_DIR: Path = BASE_DIR / "data"

    # Gemini Live
    GEMINI_API_KEY: str = ""
    GEMINI_USE_VERTEX: bool = False
    GEMINI_PROJECT: str = ""
    GEMINI_LOCATION: str = "us-central1"
    GEMINI_MODEL: str = "gemini-3.8-live"
    GEMINI_VOICE: str = "Kore"
    GEMINI_LANGUAGE_HINT: str = "vi-VN"
    # Context compression: ngưỡng kích hoạt và kích thước đích (token).
    GEMINI_CONTEXT_TRIGGER_TOKENS: int = 24000
    GEMINI_CONTEXT_TARGET_TOKENS: int = 12000

    # Bot
    BOT_DISPLAY_NAME: str = "Trợ lý AI (bot)"
    BOT_WAKE_WORDS: str = "trợ lý,trợ lý ơi,bot ơi,assistant"
    BOT_GATE_ENABLED: bool = True
    BOT_GATE_WINDOW_SECONDS: float = 10.0
    BOT_MAX_DURATION_SECONDS: int = 10800
    ZOOM_JOIN_TIMEOUT_SECONDS: int = 300
    HEADLESS: bool = False

    # Âm thanh (PulseAudio trong container)
    PA_CAPTURE_DEVICE: str = "zoom_out.monitor"
    PA_PLAYBACK_DEVICE: str = "bot_voice"
    AUDIO_INPUT_RATE: int = 16000
    AUDIO_OUTPUT_RATE: int = 24000
    AUDIO_CHUNK_MS: int = 40
    RECORD_AUDIO: bool = True

    @property
    def wake_words(self) -> list[str]:
        return [w.strip() for w in self.BOT_WAKE_WORDS.split(",") if w.strip()]

    @property
    def gemini_configured(self) -> bool:
        if self.GEMINI_USE_VERTEX:
            return bool(self.GEMINI_PROJECT)
        return bool(self.GEMINI_API_KEY)

    @property
    def recordings_dir(self) -> Path:
        return self.DATA_DIR / "recordings"

    def ensure_dirs(self) -> None:
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.recordings_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
