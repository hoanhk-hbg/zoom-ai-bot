"""System instruction và cơ chế chặn nói khi không được gọi tên."""

from __future__ import annotations

import time
import unicodedata
from collections.abc import Callable


def normalize(text: str) -> str:
    """Bỏ dấu tiếng Việt để so khớp wake word ổn định hơn với ASR."""
    lowered = (text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    words_only = "".join(ch if ch.isalnum() else " " for ch in without_marks)
    return " ".join(words_only.split())


def build_system_instruction(display_name: str, wake_words: list[str]) -> str:
    wake_list = ", ".join(f'"{w}"' for w in wake_words if w.strip())
    return f"""Bạn là "{display_name}", một trợ lý AI tham gia cuộc họp Zoom trực tiếp.

Bạn nghe âm thanh cuộc họp qua microphone (không có hình ảnh/video). Nhiều người có thể nói cùng lúc.

Từ khoá gọi bạn: {wake_list}.

Quy tắc bắt buộc:
1. Chỉ trả lời khi có người gọi bạn bằng một trong các từ khoá trên, hoặc hỏi trực tiếp bạn.
2. Nếu mọi người đang nói chuyện với nhau, KHÔNG phải với bạn, hãy im lặng hoàn toàn.
3. Trả lời bằng tiếng Việt, ngắn gọn 1-3 câu, nói tự nhiên như một đồng nghiệp.
4. Không đọc lại bản chép lời, không tóm tắt cuộc họp trừ khi được yêu cầu.
5. Khi bị ngắt lời, dừng nói ngay lập tức.
6. Nếu câu hỏi chưa rõ, hỏi lại ngắn gọn thay vì đoán.
7. Không bịa thông tin không có trong cuộc họp; nếu không biết, nói không biết.
"""


class SilenceGate:
    """Chỉ mở cổng phát âm thanh khi bot vừa được gọi tên.

    Gemini Live dùng VAD tự động nên nó vẫn trả lời các câu nói vu vơ. Cổng này
    chặn ở phía phát: audio của model bị bỏ nếu trong ``window`` giây gần nhất
    không có wake word trong input transcription.
    """

    def __init__(
        self,
        wake_words: list[str],
        window_seconds: float = 10.0,
        enabled: bool = True,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._wake_words = [normalize(w) for w in wake_words if normalize(w)]
        self._window = window_seconds
        self._enabled = enabled
        self._clock = clock
        self._open_until = 0.0
        self._turn_text = ""
        self.last_wake_at: float | None = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    def feed_user_text(self, text: str) -> bool:
        """Nạp thêm một mẩu input transcription. Trả về True nếu vừa nghe wake word."""
        if not text:
            return False
        self._turn_text = f"{self._turn_text} {text}".strip()
        haystack = normalize(self._turn_text)
        if any(word and word in haystack for word in self._wake_words):
            now = self._clock()
            self._open_until = now + self._window
            self.last_wake_at = now
            return True
        return False

    def on_user_turn_complete(self) -> None:
        self._turn_text = ""

    def allows_playback(self) -> bool:
        if not self._enabled:
            return True
        return self._clock() < self._open_until

    def close(self) -> None:
        self._open_until = 0.0
