"""Test parse link Zoom - không cần mạng hay phòng họp thật."""

from __future__ import annotations

import pytest

from app.zoom_url import InvalidZoomUrl, parse_zoom_url


def test_join_url_with_pwd() -> None:
    meeting = parse_zoom_url("https://us06web.zoom.us/j/12345678901?pwd=abc123")
    assert meeting.host == "us06web.zoom.us"
    assert meeting.meeting_id == "12345678901"
    assert meeting.passcode == "abc123"
    assert meeting.web_url.startswith("https://us06web.zoom.us/wc/join/12345678901?")
    assert "pwd=abc123" in meeting.web_url


def test_join_url_without_pwd() -> None:
    meeting = parse_zoom_url("https://zoom.us/j/12345678901")
    assert meeting.passcode is None
    assert "pwd=" not in meeting.web_url
    assert meeting.web_url.endswith("/wc/join/12345678901?prefer=1&browser=1")


def test_web_client_url() -> None:
    meeting = parse_zoom_url("https://zoom.us/wc/join/1234567890?pwd=x")
    assert meeting.meeting_id == "1234567890"
    assert meeting.passcode == "x"


def test_zoom_com_domain() -> None:
    meeting = parse_zoom_url("https://zoom.com/j/987654321")
    assert meeting.host == "zoom.com"
    assert meeting.meeting_id == "987654321"


def test_meeting_id_with_spaces_and_dash() -> None:
    meeting = parse_zoom_url("https://zoom.us/j/123-456-7890")
    assert meeting.meeting_id == "1234567890"


def test_no_scheme_is_accepted() -> None:
    meeting = parse_zoom_url("zoom.us/j/12345678901")
    assert meeting.host == "zoom.us"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://evil.com/zoom.us/j/12345678901",
        "https://zoom.us.evil.com/j/12345678901",
        "ftp://zoom.us/j/12345678901",
        "https://zoom.us/j/abc",
        "https://zoom.us/j/123",
        "https://zoom.us/my/vanity",
    ],
)
def test_invalid_urls(url: str) -> None:
    with pytest.raises(InvalidZoomUrl):
        parse_zoom_url(url)
