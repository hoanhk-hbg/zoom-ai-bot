"""Điều khiển Chromium vào phòng Zoom bằng Playwright.

Selector của Zoom Web Client thay đổi theo thời gian; mọi chỗ đều thử nhiều
selector (aria-label, role, text, id) và ghi log cái đã khớp. Khi lỗi, chụp
screenshot vào ``DATA_DIR`` để dễ debug trên giao diện thật.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from app.zoom_url import ZoomMeeting

StateCallback = Callable[[str, str], Awaitable[None]]


class JoinError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


NAME_INPUT_SELECTORS = [
    "#input-for-name",
    "#inputname",
    'input[name="name"]',
    'input[placeholder*="name" i]',
    'input[placeholder*="tên" i]',
    'input[aria-label*="name" i]',
    'input[aria-label*="tên" i]',
]

PASSCODE_INPUT_SELECTORS = [
    "#inputpasscode",
    'input[name="passcode"]',
    'input[placeholder*="passcode" i]',
    'input[placeholder*="mật khẩu" i]',
    'input[aria-label*="passcode" i]',
]

JOIN_BUTTON_SELECTORS = [
    "button.preview-join-button",
    "#joinBtn",
    'button[type="submit"]',
    'button:has-text("Join")',
    'button:has-text("Tham gia")',
    '[role="button"]:has-text("Join")',
]

BROWSER_LINK_SELECTORS = [
    'a:has-text("Join from your browser")',
    'a:has-text("Join from browser")',
    'button:has-text("Join from your browser")',
    'a:has-text("Tham gia từ trình duyệt")',
]

AUDIO_JOIN_SELECTORS = [
    'button:has-text("Join Audio by Computer")',
    'button:has-text("Tham gia âm thanh bằng máy tính")',
    'button:has-text("Computer Audio")',
    'button:has-text("Âm thanh máy tính")',
    '[role="button"]:has-text("Join Audio by Computer")',
]

UNMUTE_SELECTORS = [
    'button[aria-label*="unmute" i]',
    'button[aria-label*="bật tiếng" i]',
    'button:has-text("Unmute")',
    'button:has-text("Bật tiếng")',
    '[role="button"][aria-label*="unmute" i]',
]

IN_MEETING_SELECTORS = [
    'button[aria-label*="leave" i]',
    'button[aria-label*="rời" i]',
    "#wc-footer",
    ".meeting-app",
    '[class*="meeting-app"]',
]

WAITING_ROOM_PATTERNS = [
    r"waiting for the host",
    r"host has joined",
    r"will let you in soon",
    r"waiting room",
    r"meeting has not started",
    r"đang chờ",
    r"chờ chủ phòng",
    r"chủ trì sẽ cho bạn vào",
    r"cuộc họp chưa bắt đầu",
]

WAIT_BUTTON_SELECTORS = [
    'button:has-text("Wait")',
    'button:has-text("Chờ")',
    '[role="button"]:has-text("Wait")',
]

ERROR_PATTERNS: list[tuple[str, str, list[str]]] = [
    (
        "invalid_meeting",
        "Invalid meeting ID or the meeting does not exist.",
        [
            r"invalid meeting id",
            r"meeting id is invalid",
            r"meeting not found",
            r"check your meeting code",
            r"liên kết cuộc họp này không hợp lệ",
            r"meeting link is invalid",
            r"mã cuộc họp không hợp lệ",
            r"không tìm thấy cuộc họp",
        ],
    ),
    (
        "wrong_passcode",
        "Incorrect meeting passcode.",
        [
            r"incorrect passcode",
            r"invalid passcode",
            r"passcode is incorrect",
            r"mật khẩu không đúng",
            r"mật khẩu cuộc họp không hợp lệ",
        ],
    ),
    (
        "captcha",
        "Zoom requires human verification/CAPTCHA. The bot does not bypass CAPTCHA.",
        [
            r"verify you are human",
            r"xác minh bạn là người",
            r"i'm not a robot",
            r"tôi không phải là robot",
            r"type the characters",
            r"nhập các ký tự",
        ],
    ),
    (
        "browser_unsupported",
        "The Zoom Web Client does not support this browser.",
        [r"browser.*not supported", r"trình duyệt.*không được hỗ trợ"],
    ),
    (
        "removed",
        "The bot was removed from the meeting.",
        [r"removed from the meeting", r"bị xóa khỏi cuộc họp", r"đã bị mời ra"],
    ),
    (
        "meeting_ended",
        "The meeting has ended.",
        [r"meeting has ended", r"meeting is over", r"cuộc họp đã kết thúc"],
    ),
]

ENDED_PATTERNS = [
    r"meeting has ended",
    r"meeting is over",
    r"host has ended",
    r"you have been removed",
    r"cuộc họp đã kết thúc",
    r"bạn đã bị xóa khỏi",
]

# Chỉ coi là CAPTCHA khi có challenge thật: iframe reCAPTCHA/hCaptcha đủ lớn
# hoặc container challenge hiện rõ. Không bắt theo chữ "captcha" chung chung vì
# Zoom luôn có dòng thông báo "Zoom is protected by reCAPTCHA..." ở chân trang.
CAPTCHA_IFRAME_SELECTORS = [
    'iframe[src*="recaptcha"]',
    'iframe[title*="recaptcha" i]',
    'iframe[src*="hcaptcha"]',
    'iframe[src*="turnstile"]',
]
CAPTCHA_ELEMENT_SELECTORS = [
    "#g-recaptcha",
    ".g-recaptcha",
    "#challenge-form",
    "#captcha",
    '[class*="captcha-challenge"]',
]


async def _visible_text(page: Page, patterns: list[str], timeout_ms: int = 250) -> str | None:
    for pattern in patterns:
        locator = page.get_by_text(re.compile(pattern, re.IGNORECASE)).first
        try:
            if await locator.is_visible(timeout=timeout_ms):
                return (await locator.inner_text()).strip()
        except (PlaywrightTimeoutError, Exception):
            continue
    return None


async def _click_first(page: Page, selectors: list[str], timeout_ms: int = 2000) -> str | None:
    deadline = asyncio.get_running_loop().time() + timeout_ms / 1000
    while True:
        for selector in selectors:
            locator = page.locator(selector).first
            try:
                if await locator.is_visible():
                    await locator.click()
                    return selector
            except Exception:
                continue
        if asyncio.get_running_loop().time() >= deadline:
            return None
        await asyncio.sleep(0.25)


async def _fill_first(page: Page, selectors: list[str], value: str) -> str | None:
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            if await locator.is_visible():
                await locator.fill(value)
                return selector
        except Exception:
            continue
    return None


async def _captcha_challenge_visible(page: Page) -> bool:
    for selector in CAPTCHA_ELEMENT_SELECTORS:
        try:
            if await page.locator(selector).first.is_visible(timeout=100):
                return True
        except Exception:
            continue
    for selector in CAPTCHA_IFRAME_SELECTORS:
        try:
            locator = page.locator(selector).first
            if not await locator.is_visible(timeout=100):
                continue
            box = await locator.bounding_box()
            # Badge reCAPTCHA nhỏ (~70x60) luôn hiện trên nhiều trang; chỉ chặn
            # khi iframe đủ lớn để là challenge thật.
            if box and box["width"] >= 200 and box["height"] >= 100:
                return True
        except Exception:
            continue
    return False


async def _check_errors(page: Page) -> None:
    for code, message, patterns in ERROR_PATTERNS:
        text = await _visible_text(page, patterns)
        if text:
            raise JoinError(code, f"{message} ({text[:120]})")

    if await _captcha_challenge_visible(page):
        raise JoinError(
            "captcha",
            "Zoom requires human verification (CAPTCHA). The bot does not bypass CAPTCHA.",
        )

    # Zoom hiển thị lỗi chung trong .error-message (ví dụ "Liên kết cuộc họp này
    # không hợp lệ (3.001)"). Phân loại nhanh vài trường hợp hay gặp.
    locator = page.locator(".error-message").first
    try:
        if not await locator.is_visible(timeout=150):
            return
        text = (await locator.inner_text()).strip()
    except PlaywrightTimeoutError:
        return
    except Exception:
        return
    if not text:
        return
    lowered = text.lower()
    if "chưa bắt đầu" in lowered or "not started" in lowered:
        return  # để vòng chờ xử lý
    if "mật khẩu" in lowered or "passcode" in lowered:
        raise JoinError("wrong_passcode", f"Incorrect meeting passcode ({text[:120]}).")
    if "không hợp lệ" in lowered or "invalid" in lowered or "not found" in lowered:
        raise JoinError("invalid_meeting", f"Invalid meeting link ({text[:120]}).")
    raise JoinError("zoom_error", f"Zoom reported an error: {text[:160]}")


async def _ensure_unmuted(page: Page) -> bool:
    clicked = await _click_first(page, UNMUTE_SELECTORS, timeout_ms=3000)
    return clicked is not None


async def join_zoom(
    page: Page,
    meeting: ZoomMeeting,
    *,
    display_name: str,
    passcode: str | None,
    timeout_s: int,
    on_state: StateCallback,
    screenshot_dir: Path | None = None,
    stop_requested: Callable[[], bool] | None = None,
) -> None:
    await on_state("joining", f"Opening Zoom Web Client: {meeting.web_url}")
    await page.goto(meeting.web_url, wait_until="domcontentloaded", timeout=60_000)
    await asyncio.sleep(2.5)

    # Trang đôi khi chèn link "Join from your browser" trước khi vào web client.
    await _click_first(page, BROWSER_LINK_SELECTORS, timeout_ms=1500)

    await _check_errors(page)

    # Passcode: ưu tiên ?pwd= trong link, sau đó tới passcode người dùng nhập.
    effective_passcode = meeting.passcode or passcode
    passcode_field = await _fill_first(page, PASSCODE_INPUT_SELECTORS, effective_passcode or "")
    if passcode_field and not effective_passcode:
        raise JoinError(
            "passcode_required",
            "Zoom is asking for a meeting passcode. Enter it in the optional field or use a link with ?pwd=.",
        )

    name_field = await _fill_first(page, NAME_INPUT_SELECTORS, display_name)
    if not name_field:
        # Trang có thể còn đang tải hoặc hiện lỗi muộn - chờ thêm một chút.
        for _ in range(10):
            await _check_errors(page)
            name_field = await _fill_first(page, NAME_INPUT_SELECTORS, display_name)
            if name_field:
                break
            await asyncio.sleep(0.5)
    if not name_field:
        raise JoinError("name_input_missing", "Could not find the name field on the Zoom page.")
    await on_state("joining", "Display name entered.")

    join_clicked = await _click_first(page, JOIN_BUTTON_SELECTORS, timeout_ms=10_000)
    if not join_clicked:
        await _check_errors(page)
        raise JoinError("join_button_missing", "Could not find the Join button on the Zoom page.")
    await on_state("joining", "Join requested - waiting for the meeting.")

    deadline = asyncio.get_running_loop().time() + timeout_s
    waiting_reported = False
    while asyncio.get_running_loop().time() < deadline:
        if stop_requested is not None and stop_requested():
            raise JoinError("stopped", "Bot stopped on request.")
        await _check_errors(page)

        audio_clicked = await _click_first(page, AUDIO_JOIN_SELECTORS, timeout_ms=300)
        if audio_clicked:
            await asyncio.sleep(1.0)
            unmuted = await _ensure_unmuted(page)
            await on_state(
                "in_meeting",
                "Joined the meeting and connected computer audio."
                + (" Microphone unmuted." if unmuted else " Microphone still muted."),
            )
            return

        if await _visible_text(page, WAITING_ROOM_PATTERNS):
            if not waiting_reported:
                waiting_reported = True
                await _click_first(page, WAIT_BUTTON_SELECTORS, timeout_ms=500)
                await on_state("waiting_room", "Waiting for the host to admit the bot...")
            await asyncio.sleep(1.0)
            continue

        if await _is_in_meeting(page):
            unmuted = await _ensure_unmuted(page)
            await on_state(
                "in_meeting",
                "Joined the meeting." + (" Microphone unmuted." if unmuted else ""),
            )
            return

        await asyncio.sleep(0.5)

    if screenshot_dir is not None:
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        try:
            await page.screenshot(path=str(screenshot_dir / "join-timeout.png"))
        except Exception:
            pass
    if waiting_reported:
        raise JoinError("waiting_room_timeout", "The host did not admit the bot in time.")
    raise JoinError("join_timeout", "Timed out waiting to join the Zoom meeting.")


async def _is_in_meeting(page: Page) -> bool:
    for selector in IN_MEETING_SELECTORS:
        try:
            if await page.locator(selector).first.is_visible(timeout=200):
                return True
        except Exception:
            continue
    return False


async def meeting_end_reason(page: Page) -> str | None:
    """Trả về lý do nếu cuộc họp đã kết thúc/bot bị mời ra, ngược lại None."""
    for pattern in ENDED_PATTERNS:
        try:
            locator = page.get_by_text(re.compile(pattern, re.IGNORECASE)).first
            if await locator.is_visible(timeout=100):
                return (await locator.inner_text()).strip()[:200]
        except Exception:
            continue
    return None
