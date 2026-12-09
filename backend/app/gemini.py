"""Gemini Live session: gửi audio cuộc họp, nhận giọng nói + bản chép lời.

Dùng SDK chính thức ``google-genai`` (không dùng ``google-generativeai`` đã
ngừng). Có session resumption và context window compression để họp dài không
bị ngắt.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from google import genai
from google.genai import types

from app.audio import AudioBridge
from app.config import Settings
from app.prompt import SilenceGate, build_system_instruction

EventCallback = Callable[[dict[str, Any]], Awaitable[None]]


def clean_text(text: str) -> str:
    if not text:
        return ""
    return " ".join(text.replace("\x00", " ").split())


def append_transcript_chunk(chunks: list[str], new_text: str) -> bool:
    """Ghép chunk transcription, tránh lặp (API có thể gửi lại phần đã gửi)."""
    clean = clean_text(new_text)
    if not clean:
        return False
    if not chunks:
        chunks.append(clean)
        return True
    combined = " ".join(chunks)
    if clean == combined or clean == chunks[-1]:
        return False
    if clean.startswith(combined):
        chunks.clear()
        chunks.append(clean)
        return True
    if clean.startswith(chunks[-1]):
        chunks[-1] = clean
        return True
    chunks.append(clean)
    return True


class _ReconnectRequested(Exception):
    """GoAway: chủ động mở connection mới bằng session resumption handle."""


class GeminiLiveSession:
    def __init__(
        self,
        settings: Settings,
        *,
        playback: AudioBridge,
        gate: SilenceGate,
        on_event: EventCallback,
        logger: logging.Logger | None = None,
    ) -> None:
        self.settings = settings
        self.playback = playback
        self.gate = gate
        self.on_event = on_event
        self.logger = logger or logging.getLogger("gemini")

        self._client = (
            genai.Client(
                vertexai=True,
                project=settings.GEMINI_PROJECT,
                location=settings.GEMINI_LOCATION,
            )
            if settings.GEMINI_USE_VERTEX
            else genai.Client(api_key=settings.GEMINI_API_KEY)
        )
        self._session_any: Any = None
        self._send_lock = asyncio.Lock()
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._handle: str | None = None
        self._reconnects = 0

        self._user_chunks: list[str] = []
        self._model_chunks: list[str] = []
        self._dropped_audio_chunks = 0
        self._sent_audio_chunks = 0

    @property
    def gate_open(self) -> bool:
        return self.gate.allows_playback()

    @property
    def handle(self) -> str | None:
        return self._handle

    @property
    def stats(self) -> dict[str, int]:
        return {
            "reconnects": self._reconnects,
            "sent_audio_chunks": self._sent_audio_chunks,
            "dropped_audio_chunks": self._dropped_audio_chunks,
        }

    async def start(self) -> None:
        if self._task is not None:
            return
        self._task = asyncio.create_task(self._run(), name="gemini-live")

    async def send_audio(self, pcm: bytes) -> None:
        session = self._session_any
        if session is None or self._stop.is_set():
            self._dropped_audio_chunks += 1
            return
        blob = types.Blob(data=pcm, mime_type=f"audio/pcm;rate={self.settings.AUDIO_INPUT_RATE}")
        try:
            async with self._send_lock:
                await session.send_realtime_input(audio=blob)
            self._sent_audio_chunks += 1
        except Exception as exc:  # connection vừa đóng
            self.logger.debug("Không gửi được audio tới Gemini: %s", exc)
            self._dropped_audio_chunks += 1

    async def close(self) -> None:
        self._stop.set()
        session = self._session_any
        if session is not None:
            try:
                await session.close()
            except Exception:
                pass
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    # ------------------------------------------------------------------ nội bộ

    def _build_config(self) -> types.LiveConnectConfig:
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=self.settings.GEMINI_VOICE
                    )
                ),
            ),
            system_instruction=build_system_instruction(
                self.settings.BOT_DISPLAY_NAME, self.settings.wake_words
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(
                language_codes=[self.settings.GEMINI_LANGUAGE_HINT]
            )
            if self.settings.GEMINI_LANGUAGE_HINT
            else types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            session_resumption=types.SessionResumptionConfig(handle=self._handle),
            context_window_compression=types.ContextWindowCompressionConfig(
                trigger_tokens=self.settings.GEMINI_CONTEXT_TRIGGER_TOKENS,
                sliding_window=types.SlidingWindow(
                    target_tokens=self.settings.GEMINI_CONTEXT_TARGET_TOKENS
                ),
            ),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    prefix_padding_ms=100,
                    silence_duration_ms=600,
                )
            ),
        )

    async def _emit(self, event: dict[str, Any]) -> None:
        try:
            await self.on_event(event)
        except Exception:
            self.logger.exception("Lỗi khi phát event %s", event.get("type"))

    async def _run(self) -> None:
        backoff = 1.0
        failed_attempts = 0
        while not self._stop.is_set():
            try:
                config = self._build_config()
                await self._emit(
                    {
                        "type": "gemini",
                        "state": "connecting",
                        "detail": f"Connecting Gemini Live ({self.settings.GEMINI_MODEL})"
                        + (" - resume" if self._handle else ""),
                    }
                )
                async with self._client.aio.live.connect(
                    model=self.settings.GEMINI_MODEL, config=config
                ) as session:
                    self._session_any = session
                    backoff = 1.0
                    failed_attempts = 0
                    await self._emit(
                        {
                            "type": "gemini",
                            "state": "connected",
                            "detail": "Gemini Live connected.",
                        }
                    )
                    await self._receive_loop(session)
                    if not self._stop.is_set():
                        # Server đóng bình thường: chờ ngắn rồi nối lại với handle.
                        await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                raise
            except _ReconnectRequested:
                self._reconnects += 1
                self.logger.info("GoAway: mở connection mới bằng session resumption.")
            except Exception as exc:
                self._session_any = None
                failed_attempts += 1
                self.logger.warning("Gemini Live lỗi (lần %s): %s", failed_attempts, exc)
                await self._emit(
                    {
                        "type": "gemini",
                        "state": "error",
                        "detail": f"Gemini connection lost: {exc}"[:300],
                    }
                )
                if failed_attempts >= 3 and self._handle:
                    # Handle có thể đã hết hạn - thử lại từ đầu.
                    self._handle = None
                    failed_attempts = 0
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 15.0)
            finally:
                self._session_any = None

    async def _receive_loop(self, session: Any) -> None:
        async for message in session.receive():
            if self._stop.is_set():
                return
            await self._handle_message(message)

    async def _handle_message(self, message: types.LiveServerMessage) -> None:
        update = message.session_resumption_update
        if update and update.resumable and update.new_handle:
            self._handle = update.new_handle

        if message.go_away is not None:
            await self._emit(
                {
                    "type": "gemini",
                    "state": "go_away",
                    "detail": f"Gemini is about to close the connection ({message.go_away.time_left or '?'} left).",
                }
            )
            raise _ReconnectRequested()

        server_content = message.server_content
        if server_content is None:
            return

        if server_content.interrupted:
            await self.playback.interrupt()
            await self._finalize_model(interrupted=True)
            await self._emit({"type": "interrupted", "detail": "The user interrupted the bot."})

        transcription = server_content.input_transcription
        if transcription and transcription.text:
            text = transcription.text
            if append_transcript_chunk(self._user_chunks, text):
                woke = self.gate.feed_user_text(text)
                await self._emit(
                    {
                        "type": "transcript",
                        "role": "user",
                        "text": " ".join(self._user_chunks).strip(),
                        "final": False,
                    }
                )
                if woke:
                    await self._emit({"type": "wake_word", "detail": "Wake word detected."})

        output = server_content.output_transcription
        if output and output.text:
            if append_transcript_chunk(self._model_chunks, output.text):
                await self._emit(
                    {
                        "type": "transcript",
                        "role": "model",
                        "text": " ".join(self._model_chunks).strip(),
                        "final": False,
                    }
                )

        model_turn = server_content.model_turn
        if model_turn and model_turn.parts:
            for part in model_turn.parts:
                inline = part.inline_data
                if inline and inline.data:
                    if self.gate.allows_playback():
                        self.playback.enqueue_audio(inline.data)
                    else:
                        self._dropped_audio_chunks += 1

        if server_content.turn_complete:
            await self._finalize_user()
            await self._finalize_model()

    async def _finalize_user(self) -> None:
        if self._user_chunks:
            text = " ".join(self._user_chunks).strip()
            self._user_chunks.clear()
            if text:
                await self._emit(
                    {"type": "transcript", "role": "user", "text": text, "final": True}
                )
        self.gate.on_user_turn_complete()

    async def _finalize_model(self, interrupted: bool = False) -> None:
        if self._model_chunks:
            text = " ".join(self._model_chunks).strip()
            self._model_chunks.clear()
            if text:
                await self._emit(
                    {
                        "type": "transcript",
                        "role": "model",
                        "text": text,
                        "final": True,
                        "interrupted": interrupted,
                    }
                )
