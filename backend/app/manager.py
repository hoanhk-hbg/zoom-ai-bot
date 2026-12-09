"""Quản lý vòng đời bot: 1 bot, 1 cuộc họp tại một thời điểm."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

from app.audio import AudioBridge
from app.config import Settings
from app.events import EventHub
from app.gemini import GeminiLiveSession
from app.prompt import SilenceGate
from app.zoom_join import JoinError, join_zoom, meeting_end_reason
from app.zoom_url import ZoomMeeting, parse_zoom_url

logger = logging.getLogger("bot")


class BotAlreadyRunning(RuntimeError):
    pass


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class BotSession:
    def __init__(self, meeting: ZoomMeeting, passcode: str | None) -> None:
        self.meeting = meeting
        self.passcode = passcode
        self.state = "starting"
        self.detail = "Starting bot..."
        self.error: str | None = None
        self.started_at = _utc_now_iso()
        self.ended_at: str | None = None
        self.transcript: list[dict[str, Any]] = []
        self.audio_stats: dict[str, int] | None = None
        self.gemini_stats: dict[str, int] | None = None
        self.record_path: str | None = None
        self.gemini_configured = False
        self.gate_open: bool | None = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "detail": self.detail,
            "error": self.error,
            "meeting_url": self.meeting.original_url,
            "web_url": self.meeting.web_url,
            "meeting_id": self.meeting.meeting_id,
            "display_name": None,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "record_path": self.record_path,
            "audio": self.audio_stats,
            "gemini": self.gemini_stats,
            "gemini_configured": self.gemini_configured,
            "gate_open": self.gate_open,
        }


class BotManager:
    def __init__(self, settings: Settings, hub: EventHub) -> None:
        self.settings = settings
        self.hub = hub
        self._session: BotSession | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._lock = asyncio.Lock()
        self._bridge: AudioBridge | None = None

    def status(self) -> dict[str, Any]:
        if self._session is None:
            return {
                "state": "idle",
                "detail": "No bot is running.",
                "error": None,
                "meeting_url": None,
                "started_at": None,
                "ended_at": None,
                "record_path": None,
                "audio": None,
                "gemini": None,
                "gemini_configured": self.settings.gemini_configured,
            }
        snap = self._session.snapshot()
        snap["display_name"] = self.settings.BOT_DISPLAY_NAME
        snap["gemini_configured"] = self.settings.gemini_configured
        return snap

    def transcript(self) -> list[dict[str, Any]]:
        return list(self._session.transcript) if self._session else []

    def recent_audio_wav(self, seconds: float = 10.0) -> bytes:
        if self._bridge is None:
            return b""
        return self._bridge.recent_wav(seconds)

    async def play_wav(self, path: Path) -> None:
        bridge = self._bridge
        if bridge is None or not self.running:
            raise RuntimeError("The bot is not in a meeting, so it cannot play audio yet.")
        await bridge.play_wav_file(path)

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self, meeting_url: str, passcode: str | None = None) -> dict[str, Any]:
        async with self._lock:
            if self.running:
                raise BotAlreadyRunning("A bot is already running. Leave the meeting first.")
            meeting = parse_zoom_url(meeting_url)
            self._stop = asyncio.Event()
            self._session = BotSession(meeting, passcode)
            self._session.gemini_configured = self.settings.gemini_configured
            self._task = asyncio.create_task(self._run(self._session), name="zoom-bot")
            await self._publish_status()
            return self.status()

    async def stop(self) -> dict[str, Any]:
        async with self._lock:
            task = self._task
            if task is None or task.done():
                return self.status()
            self._stop.set()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=25)
        except asyncio.TimeoutError:
            logger.warning("Bot không dừng kịp, huỷ task.")
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        return self.status()

    # ------------------------------------------------------------------ nội bộ

    async def _publish_status(self) -> None:
        if self._session is None:
            return
        self.hub.publish({"type": "status", "status": self.status()})

    async def _set_state(
        self,
        session: BotSession,
        state: str,
        detail: str,
        *,
        error: str | None = None,
    ) -> None:
        session.state = state
        session.detail = detail
        if error is not None:
            session.error = error
        logger.info("state=%s: %s", state, detail)
        await self._publish_status()

    async def _on_gemini_event(self, event: dict[str, Any]) -> None:
        session = self._session
        if session is not None and event.get("type") == "transcript" and event.get("final"):
            session.transcript.append(event)
            if len(session.transcript) > 500:
                del session.transcript[:100]
        self.hub.publish(event)

    async def _run(self, session: BotSession) -> None:
        settings = self.settings
        browser = None
        bridge: AudioBridge | None = None
        gemini: GeminiLiveSession | None = None
        capture_task: asyncio.Task[None] | None = None

        try:
            async with async_playwright() as pw:
                await self._set_state(session, "joining", "Opening Chromium...")
                browser = await pw.chromium.launch(
                    headless=settings.HEADLESS,
                    args=[
                        "--use-fake-ui-for-media-stream",
                        "--autoplay-policy=no-user-gesture-required",
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                    ],
                )
                context = await browser.new_context(
                    viewport={"width": 1280, "height": 720},
                    permissions=["microphone"],
                )
                # Zoom hay cố mở app native qua scheme zoommtg:// - chặn lại.
                await context.route("zoommtg://*", lambda route: route.abort())
                page = await context.new_page()

                async def on_state(state: str, detail: str) -> None:
                    await self._set_state(session, state, detail)

                try:
                    await join_zoom(
                        page,
                        session.meeting,
                        display_name=settings.BOT_DISPLAY_NAME,
                        passcode=session.passcode,
                        timeout_s=settings.ZOOM_JOIN_TIMEOUT_SECONDS,
                        on_state=on_state,
                        screenshot_dir=settings.DATA_DIR,
                        stop_requested=self._stop.is_set,
                    )
                except JoinError as exc:
                    if exc.code != "stopped":
                        try:
                            settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
                            await page.screenshot(
                                path=str(settings.DATA_DIR / f"error-{exc.code}.png")
                            )
                        except Exception:
                            logger.warning("Không chụp được screenshot lỗi", exc_info=True)
                    raise

                bridge = AudioBridge(
                    capture_device=settings.PA_CAPTURE_DEVICE,
                    playback_device=settings.PA_PLAYBACK_DEVICE,
                    input_rate=settings.AUDIO_INPUT_RATE,
                    output_rate=settings.AUDIO_OUTPUT_RATE,
                    chunk_ms=settings.AUDIO_CHUNK_MS,
                    logger=logger,
                )
                self._bridge = bridge
                record_path = (
                    settings.recordings_dir
                    / f"meeting-{datetime.now().strftime('%Y%m%d-%H%M%S')}.wav"
                    if settings.RECORD_AUDIO
                    else None
                )
                await bridge.start(record_path=record_path)
                session.record_path = str(record_path) if record_path else None

                if settings.gemini_configured:
                    gate = SilenceGate(
                        settings.wake_words,
                        window_seconds=settings.BOT_GATE_WINDOW_SECONDS,
                        enabled=settings.BOT_GATE_ENABLED,
                    )
                    gemini = GeminiLiveSession(
                        settings,
                        playback=bridge,
                        gate=gate,
                        on_event=self._on_gemini_event,
                        logger=logging.getLogger("gemini"),
                    )
                    await gemini.start()
                else:
                    await self._set_state(
                        session,
                        "listening_only",
                        "Gemini is not configured (API key or Vertex) - the bot will only listen and record.",
                    )

                capture_task = asyncio.create_task(
                    self._pump_capture(bridge, gemini), name="audio-capture"
                )
                await self._monitor(session, page, capture_task, bridge, gemini)
        except JoinError as exc:
            if exc.code == "stopped":
                await self._set_state(session, "ended", "Bot stopped on request.")
            else:
                await self._set_state(session, "error", exc.message, error=exc.code)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Bot lỗi không mong đợi")
            await self._set_state(session, "error", f"Bot error: {exc}"[:300], error="internal_error")
        finally:
            self._stop.set()
            if capture_task is not None:
                capture_task.cancel()
                try:
                    await capture_task
                except (asyncio.CancelledError, Exception):
                    pass
            if gemini is not None:
                await gemini.close()
                session.gemini_stats = gemini.stats
            if bridge is not None:
                await bridge.stop()
                session.audio_stats = bridge.stats
            if browser is not None:
                try:
                    await browser.close()
                except Exception:
                    pass
            session.ended_at = _utc_now_iso()
            if session.state not in ("error", "ended"):
                await self._set_state(session, "ended", "Bot left the meeting.", error=None)
            else:
                await self._publish_status()

    async def _pump_capture(
        self, bridge: AudioBridge, gemini: GeminiLiveSession | None
    ) -> None:
        async for chunk in bridge.capture_chunks():
            if self._stop.is_set():
                return
            if gemini is not None:
                await gemini.send_audio(chunk)

    async def _monitor(
        self,
        session: BotSession,
        page: Any,
        capture_task: asyncio.Task[None],
        bridge: AudioBridge,
        gemini: GeminiLiveSession | None,
    ) -> None:
        loop = asyncio.get_running_loop()
        started = loop.time()
        while not self._stop.is_set():
            session.audio_stats = bridge.stats
            if gemini is not None:
                session.gemini_stats = gemini.stats
                session.gate_open = gemini.gate_open
            await self._publish_status()
            if loop.time() - started >= self.settings.BOT_MAX_DURATION_SECONDS:
                await self._set_state(session, "ended", "Maximum duration reached.")
                return
            reason = await meeting_end_reason(page)
            if reason:
                await self._set_state(session, "ended", f"Meeting ended: {reason}")
                return
            if capture_task.done():
                exc = capture_task.exception()
                if exc:
                    await self._set_state(
                        session, "error", f"Audio stream error: {exc}"[:300], error="audio_error"
                    )
                else:
                    await self._set_state(session, "ended", "Audio stream stopped.")
                return
            await asyncio.sleep(2.0)
