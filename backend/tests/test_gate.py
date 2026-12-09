"""Test cổng chặn nói khi không được gọi tên."""

from __future__ import annotations

from app.prompt import SilenceGate, normalize


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_normalize_vietnamese() -> None:
    assert normalize("Trợ lý ơi!") == "tro ly oi"
    assert normalize("Bật tiếng") == "bat tieng"
    assert normalize("đúng") == "dung"


def test_gate_closed_until_wake_word() -> None:
    clock = FakeClock()
    gate = SilenceGate(["trợ lý"], window_seconds=10, clock=clock)
    assert gate.allows_playback() is False
    assert gate.feed_user_text("xin chào mọi người") is False
    assert gate.allows_playback() is False
    assert gate.feed_user_text("trợ lý ơi") is True
    assert gate.allows_playback() is True


def test_gate_window_expires() -> None:
    clock = FakeClock()
    gate = SilenceGate(["trợ lý"], window_seconds=10, clock=clock)
    gate.feed_user_text("trợ lý ơi")
    clock.now = 9.9
    assert gate.allows_playback() is True
    clock.now = 10.1
    assert gate.allows_playback() is False


def test_gate_disabled_always_allows() -> None:
    gate = SilenceGate(["trợ lý"], enabled=False)
    assert gate.allows_playback() is True
