"""REST + SSE API cho giao diện điều khiển bot."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from app.events import Event
from app.manager import BotAlreadyRunning
from app.zoom_url import InvalidZoomUrl

router = APIRouter(prefix="/api")


class JoinRequest(BaseModel):
    meeting_url: str
    passcode: str | None = None


class PlayRequest(BaseModel):
    path: str


def _sse(event: Event) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/bot/join")
async def join_bot(payload: JoinRequest, request: Request) -> dict[str, Any]:
    manager = request.app.state.manager
    try:
        return await manager.start(payload.meeting_url, payload.passcode)
    except InvalidZoomUrl as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except BotAlreadyRunning as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/bot/leave")
async def leave_bot(request: Request) -> dict[str, Any]:
    return await request.app.state.manager.stop()


@router.get("/status")
async def status(request: Request) -> dict[str, Any]:
    return request.app.state.manager.status()


@router.get("/transcript")
async def transcript(request: Request) -> list[dict[str, Any]]:
    return request.app.state.manager.transcript()


@router.get("/events")
async def events(request: Request) -> StreamingResponse:
    hub = request.app.state.hub
    queue, history = hub.subscribe()

    async def generator():
        try:
            # Gửi ngay một comment để proxy (Next.js) mở stream và EventSource
            # nhận onopen mà không phải chờ event đầu tiên.
            yield ": connected\n\n"
            for event in history:
                yield _sse(event)
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10.0)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield _sse(event)
        finally:
            hub.unsubscribe(queue)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/audio/recent.wav")
async def recent_audio(request: Request, seconds: float = 10.0) -> Response:
    data = request.app.state.manager.recent_audio_wav(seconds)
    if not data:
        raise HTTPException(status_code=404, detail="No audio recorded yet.")
    return Response(
        content=data,
        media_type="audio/wav",
        headers={"Content-Disposition": 'inline; filename="recent.wav"'},
    )


@router.get("/recordings/latest")
async def latest_recording(request: Request) -> FileResponse:
    settings = request.app.state.settings
    files = sorted(
        Path(settings.recordings_dir).glob("*.wav"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not files:
        raise HTTPException(status_code=404, detail="No recording file yet.")
    latest = files[0]
    return FileResponse(latest, media_type="audio/wav", filename=latest.name)


@router.get("/debug/screenshot")
async def latest_screenshot(request: Request) -> FileResponse:
    """Ảnh chụp màn hình Zoom lúc bot gặp lỗi (để xem bot đang thấy gì)."""
    settings = request.app.state.settings
    files = sorted(
        Path(settings.DATA_DIR).glob("*.png"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not files:
        raise HTTPException(status_code=404, detail="No debug screenshot yet.")
    return FileResponse(files[0], media_type="image/png")


@router.post("/debug/play")
async def play_wav(payload: PlayRequest, request: Request) -> dict[str, str]:
    """Phát một file WAV trong DATA_DIR qua mic ảo (để test đường âm thanh)."""
    settings = request.app.state.settings
    root = Path(settings.DATA_DIR).resolve()
    target = (root / payload.path).resolve()
    if target != root and root not in target.parents:
        raise HTTPException(status_code=400, detail="Only files inside the data directory can be played.")
    if target.suffix.lower() != ".wav" or not target.is_file():
        raise HTTPException(status_code=404, detail="WAV file not found.")
    try:
        await request.app.state.manager.play_wav(target)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "playing", "path": str(target)}
