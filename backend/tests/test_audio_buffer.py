"""Test buffer âm thanh gần nhất và ghép transcript - không cần thiết bị âm thanh."""

from __future__ import annotations

import io
import wave

from app.audio import AudioBridge
from app.gemini import append_transcript_chunk


def _make_bridge() -> AudioBridge:
    return AudioBridge(capture_device="zoom_out.monitor", playback_device="bot_voice")


def test_recent_wav_is_valid_16k_mono() -> None:
    bridge = _make_bridge()
    chunk = b"\x01\x00" * 640  # 40 ms @ 16 kHz mono s16le
    for _ in range(10):
        bridge._recent.append(chunk)  # noqa: SLF001 - test nội bộ buffer

    data = bridge.recent_wav(seconds=10)
    assert data
    with wave.open(io.BytesIO(data), "rb") as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 16_000
        assert wav.getnframes() == 640 * 10


def test_recent_wav_empty_when_no_audio() -> None:
    assert _make_bridge().recent_wav() == b""


def test_transcript_chunks_merge_without_duplicates() -> None:
    chunks: list[str] = []
    assert append_transcript_chunk(chunks, "xin chào") is True
    assert append_transcript_chunk(chunks, "xin chào") is False
    assert append_transcript_chunk(chunks, "xin chào mọi người") is True
    assert chunks == ["xin chào mọi người"]
    assert append_transcript_chunk(chunks, "hôm nay") is True
    assert chunks == ["xin chào mọi người", "hôm nay"]
