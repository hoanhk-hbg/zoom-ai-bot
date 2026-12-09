"""Hub sự kiện in-memory để đẩy trạng thái/transcript tới SSE."""

from __future__ import annotations

import asyncio
from collections import deque
from typing import Any

Event = dict[str, Any]


class EventHub:
    """Pub/sub đơn giản: mỗi subscriber nhận event qua asyncio.Queue.

    Chỉ dùng trong một event loop. Subscriber chậm bị bỏ event cũ nhất
    thay vì chặn cả hệ thống.
    """

    def __init__(self, history_size: int = 300, queue_size: int = 1000) -> None:
        self._history: deque[Event] = deque(maxlen=history_size)
        self._subscribers: set[asyncio.Queue[Event]] = set()
        self._queue_size = queue_size

    def publish(self, event: Event) -> None:
        self._history.append(event)
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def subscribe(self) -> tuple[asyncio.Queue[Event], list[Event]]:
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=self._queue_size)
        self._subscribers.add(queue)
        # Chỉ phát lại trạng thái mới nhất. Transcript đã có endpoint REST riêng,
        # phát lại toàn bộ history sẽ làm UI bị trùng dòng sau khi refresh.
        latest_status = next(
            (event for event in reversed(self._history) if event.get("type") == "status"),
            None,
        )
        return queue, ([latest_status] if latest_status else [])

    def unsubscribe(self, queue: asyncio.Queue[Event]) -> None:
        self._subscribers.discard(queue)
