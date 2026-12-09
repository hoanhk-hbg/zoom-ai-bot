"""Cầu nối âm thanh PulseAudio: capture âm thanh cuộc họp và phát giọng bot.

    Zoom (Chromium) -> sink "zoom_out" -> monitor -> parec 16 kHz -> Gemini
    Gemini -> pacat 24 kHz -> sink "bot_voice" -> mic ảo -> Chromium -> Zoom

Hai thiết bị ảo tách biệt nên bot không nghe lại chính nó. Vì vậy KHÔNG pause
capture khi bot đang nói (cần nghe người dùng ngắt lời); khi Gemini báo
``interrupted`` ta xoá hàng đợi và restart ``pacat`` để bỏ audio còn lại.
"""

from __future__ import annotations

import asyncio
import io
import wave
from collections import deque
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any


class AudioBridge:
    def __init__(
        self,
        *,
        capture_device: str,
        playback_device: str,
        input_rate: int = 16000,
        output_rate: int = 24000,
        chunk_ms: int = 40,
        logger: Any = None,
    ) -> None:
        self.capture_device = capture_device
        self.playback_device = playback_device
        self.input_rate = input_rate
        self.output_rate = output_rate
        self.chunk_bytes = input_rate * 2 * chunk_ms // 1000
        self.logger = logger

        self._capture_proc: asyncio.subprocess.Process | None = None
        self._playback_proc: asyncio.subprocess.Process | None = None
        self._play_queue: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=200)
        self._writer_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self._running = False
        self._wav: wave.Wave_write | None = None
        self.record_path: Path | None = None
        # 10 giây gần nhất để nghe thử nhanh từ giao diện.
        self._recent: deque[bytes] = deque(
            maxlen=max(1, int(10_000 / max(chunk_ms, 1)))
        )

        self.captured_bytes = 0
        self.played_bytes = 0
        self.dropped_chunks = 0
        self.interruptions = 0

    async def start(self, record_path: Path | None = None) -> None:
        if self._running:
            return
        self._running = True

        if record_path is not None:
            record_path.parent.mkdir(parents=True, exist_ok=True)
            self._wav = wave.open(str(record_path), "wb")
            self._wav.setnchannels(1)
            self._wav.setsampwidth(2)
            self._wav.setframerate(self.input_rate)
            self.record_path = record_path

        self._capture_proc = await asyncio.create_subprocess_exec(
            "parec",
            f"--device={self.capture_device}",
            "--format=s16le",
            f"--rate={self.input_rate}",
            "--channels=1",
            "--latency-msec=20",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await self._spawn_playback()
        self._writer_task = asyncio.create_task(
            self._playback_writer(), name="audio-playback-writer"
        )

    async def _spawn_playback(self) -> None:
        old = self._playback_proc
        if old is not None and old.returncode is None:
            old.kill()
            await old.wait()
        self._playback_proc = await asyncio.create_subprocess_exec(
            "pacat",
            "--playback",
            f"--device={self.playback_device}",
            "--format=s16le",
            f"--rate={self.output_rate}",
            "--channels=1",
            "--latency-msec=20",
            stdin=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )

    async def capture_chunks(self) -> AsyncIterator[bytes]:
        """Yield các chunk PCM 16-bit mono 16 kHz từ monitor của loa ảo."""
        proc = self._capture_proc
        if proc is None or proc.stdout is None:
            raise RuntimeError("AudioBridge has not been started.")

        while self._running:
            try:
                data = await proc.stdout.readexactly(self.chunk_bytes)
            except asyncio.IncompleteReadError as exc:
                if exc.partial:
                    self._handle_captured(exc.partial)
                    yield exc.partial
                break
            self._handle_captured(data)
            yield data

    def _handle_captured(self, data: bytes) -> None:
        self.captured_bytes += len(data)
        self._recent.append(data)
        if self._wav is not None:
            self._wav.writeframes(data)

    def recent_wav(self, seconds: float = 10.0) -> bytes:
        """Trả về WAV 16 kHz mono của ~``seconds`` giây âm thanh gần nhất."""
        chunks = list(self._recent)
        if not chunks:
            return b""
        chunk_seconds = self.chunk_bytes / (self.input_rate * 2)
        max_chunks = max(1, int(seconds / chunk_seconds))
        data = b"".join(chunks[-max_chunks:])
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.input_rate)
            wav.writeframes(data)
        return buffer.getvalue()

    def enqueue_audio(self, pcm: bytes) -> None:
        """Đưa audio 24 kHz của Gemini vào hàng đợi phát (không chặn receive loop)."""
        if not self._running or not pcm:
            return
        if self._play_queue.full():
            try:
                self._play_queue.get_nowait()
                self.dropped_chunks += 1
            except asyncio.QueueEmpty:
                pass
        try:
            self._play_queue.put_nowait(pcm)
        except asyncio.QueueFull:
            self.dropped_chunks += 1

    async def _playback_writer(self) -> None:
        while True:
            chunk = await self._play_queue.get()
            if chunk is None:
                return
            proc = self._playback_proc
            if proc is None or proc.stdin is None or proc.returncode is not None:
                await self._spawn_playback()
                proc = self._playback_proc
            assert proc is not None and proc.stdin is not None
            try:
                proc.stdin.write(chunk)
                await proc.stdin.drain()
                self.played_bytes += len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                if self._playback_proc is proc:
                    await self._spawn_playback()

    def _clear_queue(self) -> None:
        while True:
            try:
                self._play_queue.get_nowait()
            except asyncio.QueueEmpty:
                return

    async def interrupt(self) -> None:
        """Bỏ toàn bộ audio đang chờ/đã đệm khi người dùng ngắt lời."""
        async with self._lock:
            self._clear_queue()
            proc = self._playback_proc
            if proc is not None and proc.returncode is None:
                proc.kill()
                await proc.wait()
            if self._running:
                await self._spawn_playback()
            self.interruptions += 1

    async def play_wav_file(self, path: Path) -> None:
        """Phát file WAV bất kỳ qua mic ảo (dùng để test đường âm thanh)."""
        if not self._running:
            raise RuntimeError("The bot is not in a meeting, so it cannot play audio yet.")
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(path),
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(self.output_rate),
            "-ac",
            "1",
            "pipe:1",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        assert proc.stdout is not None
        chunk_bytes = self.output_rate * 2 * 20 // 1000  # 20 ms
        while True:
            data = await proc.stdout.read(chunk_bytes)
            if not data:
                break
            self.enqueue_audio(data)
            # Giữ nhịp gần real-time để hàng đợi không bị tràn.
            await asyncio.sleep(len(data) / (self.output_rate * 2) * 0.8)
        stderr = await proc.stderr.read() if proc.stderr else b""
        if await proc.wait() != 0:
            raise RuntimeError(f"ffmpeg failed: {stderr.decode(errors='ignore')[:300]}")

    @property
    def stats(self) -> dict[str, int]:
        return {
            "captured_bytes": self.captured_bytes,
            "played_bytes": self.played_bytes,
            "dropped_chunks": self.dropped_chunks,
            "interruptions": self.interruptions,
        }

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._clear_queue()
        try:
            self._play_queue.put_nowait(None)
        except asyncio.QueueFull:
            pass

        if self._writer_task is not None:
            self._writer_task.cancel()
            try:
                await self._writer_task
            except (asyncio.CancelledError, Exception):
                pass
            self._writer_task = None

        for proc in (self._capture_proc, self._playback_proc):
            if proc is not None and proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()

        self._capture_proc = None
        self._playback_proc = None
        if self._wav is not None:
            self._wav.close()
            self._wav = None
