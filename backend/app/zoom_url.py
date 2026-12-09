"""Parse và chuẩn hoá link cuộc họp Zoom.

Chỉ chấp nhận host ``zoom.us``/``zoom.com`` (hoặc subdomain của chúng),
không dùng regex lỏng kiểu ``zoom\\.(us|com)`` vì sẽ khớp cả
``https://evil.com/zoom.us/j/123``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlparse

ALLOWED_HOSTS = ("zoom.us", "zoom.com")
ALLOWED_FIRST_SEGMENTS = {"j", "s", "w", "wc", "my"}
MEETING_ID_RE = re.compile(r"^\d{9,11}$")


class InvalidZoomUrl(ValueError):
    """Link không phải link cuộc họp Zoom hợp lệ."""


@dataclass(frozen=True)
class ZoomMeeting:
    host: str
    meeting_id: str
    passcode: str | None
    web_url: str
    original_url: str


def _host_allowed(host: str) -> bool:
    host = host.lower().rstrip(".")
    return any(host == allowed or host.endswith(f".{allowed}") for allowed in ALLOWED_HOSTS)


def _extract_meeting_id(path: str) -> str | None:
    parts = [p for p in path.split("/") if p]
    if not parts or parts[0].lower() not in ALLOWED_FIRST_SEGMENTS:
        return None
    for part in parts[1:]:
        digits = re.sub(r"[\s-]", "", part)
        if MEETING_ID_RE.fullmatch(digits):
            return digits
    return None


def parse_zoom_url(raw: str) -> ZoomMeeting:
    """Trả về ``ZoomMeeting`` hoặc raise ``InvalidZoomUrl``.

    Hỗ trợ các dạng link phổ biến:
    - ``https://us06web.zoom.us/j/12345678901?pwd=abc``
    - ``https://zoom.us/j/12345678901`` (không có pwd)
    - ``https://zoom.us/wc/join/12345678901?pwd=abc``
    - ``https://zoom.com/s/12345678901``
    """

    raw = (raw or "").strip()
    if not raw:
        raise InvalidZoomUrl("The meeting link is empty.")

    if "://" not in raw:
        raw = f"https://{raw}"

    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise InvalidZoomUrl("The link must start with http:// or https://.")

    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or not _host_allowed(host):
        raise InvalidZoomUrl("Not a Zoom link (only zoom.us or zoom.com are accepted).")

    meeting_id = _extract_meeting_id(parsed.path)
    if not meeting_id:
        raise InvalidZoomUrl("No meeting ID (9-11 digits) found in the link.")

    query = parse_qs(parsed.query)
    passcode = None
    for key in ("pwd", "passcode"):
        values = query.get(key)
        if values and values[0].strip():
            passcode = values[0].strip()
            break

    params = {"prefer": "1", "browser": "1"}
    if passcode:
        params["pwd"] = passcode
    web_url = f"https://{host}/wc/join/{meeting_id}?{urlencode(params)}"

    return ZoomMeeting(
        host=host,
        meeting_id=meeting_id,
        passcode=passcode,
        web_url=web_url,
        original_url=raw,
    )
