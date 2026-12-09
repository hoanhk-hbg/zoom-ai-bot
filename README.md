# Zoom AI Bot

Trợ lý AI tham gia cuộc họp Zoom như một thành viên: nghe mọi người nói, trả lời **bằng giọng nói** qua Gemini Live, và hiển thị **bản chép lời hai chiều** trên giao diện web.

Phạm vi MVP: **1 bot · 1 cuộc họp · không database · không đăng nhập**.

## Kiến trúc

```
Trình duyệt (Next.js :3000)
      │  REST + SSE
      ▼
FastAPI backend (:8000) ──► BotManager ──► Playwright/Chromium ──► Zoom Web Client
      │
      └──► Gemini Live (google-genai)
```

Đường âm thanh, tất cả nằm trong container backend (Mac không cần cấp thiết bị âm thanh):

```
Zoom (Chromium) ─► sink "zoom_out" ─► monitor ─► parec 16 kHz ─► Gemini Live
Gemini Live ─► pacat 24 kHz ─► sink "bot_voice" ─► source "bot_mic" ─► Chromium/Zoom
```

Hai thiết bị ảo tách biệt nên bot không nghe lại chính nó. Vì vậy capture **không bị tạm dừng** khi bot nói - cần thiết để ngắt lời (barge-in) hoạt động.

## Yêu cầu

- Docker Desktop trên macOS (Apple Silicon hoặc Intel).
- Tài khoản Zoom, và bạn là **host** của cuộc họp.
- `GEMINI_API_KEY` (lấy tại https://aistudio.google.com/apikey). Không có key thì bot vẫn vào họp, nghe và ghi âm, nhưng không trả lời.

## Chạy nhanh

```bash
cd zoom-ai-bot
cp .env.example .env      # điền GEMINI_API_KEY
docker compose up -d --build
open http://localhost:3000
```

- Giao diện: http://localhost:3000
- API docs: http://localhost:8000/docs
- Log: `docker compose logs -f backend`

## Cấu hình

Tất cả biến nằm trong `.env` (xem `.env.example`):

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `GEMINI_API_KEY` | trống | Key Gemini (AI Studio). Trống + không dùng Vertex = chế độ chỉ nghe/ghi âm. |
| `GEMINI_USE_VERTEX` | `false` | Dùng Vertex AI thay cho API key. |
| `GEMINI_PROJECT` | trống | GCP project khi dùng Vertex. |
| `GEMINI_LOCATION` | `us-central1` | Vùng Vertex AI. |
| `GOOGLE_APPLICATION_CREDENTIALS_HOST` | `./backend/credentials.json` | File service account trên máy host được mount read-only vào container. |
| `GEMINI_MODEL` | `gemini-3.8-live` | Model Live API. |
| `GEMINI_VOICE` | `Kore` | Giọng nói của bot. |
| `GEMINI_LANGUAGE_HINT` | `vi-VN` | Gợi ý ngôn ngữ cho bản chép lời vào. |
| `GEMINI_CONTEXT_TRIGGER_TOKENS` | `24000` | Ngưỡng bật context compression. |
| `GEMINI_CONTEXT_TARGET_TOKENS` | `12000` | Kích thước đích sau khi nén. |
| `BOT_DISPLAY_NAME` | `Trợ lý AI (bot)` | Tên hiển thị trong Zoom. |
| `BOT_WAKE_WORDS` | `trợ lý,trợ lý ơi,bot ơi,assistant` | Từ khoá gọi bot. |
| `BOT_GATE_ENABLED` | `true` | Chặn phát âm thanh khi không được gọi tên. |
| `BOT_GATE_WINDOW_SECONDS` | `10` | Cửa sổ trả lời sau khi được gọi. |
| `ZOOM_JOIN_TIMEOUT_SECONDS` | `300` | Thời gian chờ vào phòng/phòng chờ. |
| `BOT_MAX_DURATION_SECONDS` | `10800` | Giới hạn cứng thời lượng bot ở trong họp. |
| `RECORD_AUDIO` | `true` | Ghi âm cuộc họp ra `./data/recordings/*.wav`. |

## Cấu hình phía Zoom

1. Tạo cuộc họp bằng tài khoản của bạn (bạn là host).
2. Nếu link có `?pwd=...`, bot dùng luôn mật khẩu đó. Nếu không, mở mục "Link không có ?pwd=?" trên giao diện để nhập mật khẩu.
3. Bật **Waiting Room** cũng được - bot sẽ chờ và bạn bấm **Admit**.
4. Nếu tài khoản hạn chế tham gia từ trình duyệt, bật **Settings → Meeting → In Meeting (Advanced) → Show a "Join from your browser" link**. Bot mở trực tiếp Zoom Web Client (`/wc/join/...`) nên không cần link này, nhưng một số tài khoản chặn web client hoàn toàn.
5. Bot vào phòng ở trạng thái mute (Zoom mặc định). Code tự bấm **Join Audio by Computer** và **Unmute**; nếu Zoom đổi giao diện, xem phần lỗi thường gặp.

> Bot không vượt CAPTCHA. Nếu Zoom yêu cầu xác minh, bot dừng và báo lỗi trên giao diện.

### Dùng Vertex AI thay API key

Nếu máy đã có service account của GCP:

```env
GEMINI_USE_VERTEX=true
GEMINI_PROJECT=<project-id>
GEMINI_LOCATION=us-central1
GOOGLE_APPLICATION_CREDENTIALS_HOST=/absolute/path/to/service-account.json
```

File JSON được mount read-only vào container tại `/app/gcp_credentials.json`. Không copy file này vào repo - `.gitignore` không bảo vệ nó, hãy để nó ở ngoài thư mục dự án.

> Lưu ý: container backend đọc được toàn bộ quyền của service account. Chỉ dùng cho MVP local.

## Sử dụng

1. Dán link Zoom, bấm **Mời bot**.
2. Theo dõi trạng thái: `Đang vào phòng` → `Chờ host duyệt` → `Trong phòng`.
3. Gọi bot: "Trợ lý ơi, ..." (hoặc từ khoá bạn cấu hình).
4. Bấm **Rời họp** để dừng bot.

## Kiểm thử theo từng mốc

**Mốc 1 - vào phòng:** bot xuất hiện trong danh sách người tham gia với tên `Trợ lý AI (bot)`.

**Mốc 2 - nghe:** trong lúc họp, mở một trong hai link ở panel *Tín hiệu* (hoặc trực tiếp):
```
http://localhost:8000/api/audio/recent.wav?seconds=10
http://localhost:8000/api/recordings/latest
```
Bản ghi đầy đủ nằm ở `./data/recordings/`.

**Mốc 3 - nói:** đặt một file WAV bất kỳ vào `./data/sample.wav`, rồi:
```bash
curl -X POST http://localhost:8000/api/debug/play \
  -H 'Content-Type: application/json' \
  -d '{"path": "sample.wav"}'
```
Người trong phòng phải nghe được file mẫu.

**Mốc 4 - Gemini Live:** hỏi bằng tiếng Việt sau khi gọi tên bot; bot trả lời bằng giọng nói; nói chen vào giữa câu để kiểm tra ngắt lời (hàng đợi audio phải bị xoá ngay).

**Mốc 5 - giao diện:** mời bot, xem trạng thái, bản chép lời, rời họp.

## Chạy test backend (không cần Docker)

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt pytest pytest-asyncio httpx
cd backend && PYTHONPATH=. ../.venv/bin/python -m pytest -q
```

Test hiện có: parse link Zoom (chấp nhận đúng host, link không có `?pwd=`, chặn host giả) và cổng wake-word.

## Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
| --- | --- |
| `Không tìm thấy nút Join` | Zoom đổi giao diện hoặc ngôn ngữ. Xem screenshot `./data/join-timeout.png`, cập nhật selector trong `backend/app/zoom_join.py`. |
| Đứng mãi ở `Chờ host duyệt` | Bạn phải bấm **Admit** trong phòng chờ (hoặc bật *Join before host*). |
| `Mật khẩu cuộc họp không đúng` | Dùng link có `?pwd=` hoặc nhập mật khẩu ở ô tuỳ chọn. |
| Lỗi CAPTCHA | Zoom yêu cầu xác minh. Bot không vượt CAPTCHA; vào họp bằng tay hoặc dùng link khác. |
| Bot đọc được bản chép lời nhưng phòng không nghe thấy | Kiểm tra `docker compose exec backend pactl list short sinks sources` phải có `zoom_out`, `bot_voice`, `bot_mic`. Trong Zoom, mic/speaker phải là thiết bị mặc định của Chromium. |
| Bot nói chen khi không ai gọi | Kiểm tra `BOT_GATE_ENABLED=true`; gate dựa trên bản chép lời đầu vào nên ASR phải nhận ra từ khoá. Có thể tắt gate để so sánh. |
| Bot im lặng hoàn toàn | Chưa có `GEMINI_API_KEY` (trạng thái `Chỉ nghe`), hoặc gate chưa mở (thử nói rõ "trợ lý ơi" hoặc tạm tắt `BOT_GATE_ENABLED`). |
| Mất chữ "SSE trực tiếp" | Mất kết nối tới backend; refresh trang, kiểm tra `docker compose ps`. |
| Gemini báo model không tồn tại | Đổi `GEMINI_MODEL` theo tài liệu Live API hiện hành. |
| Phiên Gemini tự ngắt sau 10-15 phút | Đã bật session resumption + context compression; xem log `go_away` / `Gemini Live lỗi` để biết có nối lại không. |
| Build Docker chậm trên Apple Silicon | Image backend dùng `python:3.12-slim` + Playwright tự tải Chromium bản arm64; lần build đầu tải khá nhiều. |

## Giới hạn đã biết

- Bot tham gia qua **Zoom Web Client**, không dùng Zoom Meeting SDK. Một số cuộc họp/tài khoản có thể chặn tham gia từ trình duyệt.
- Selector Zoom có thể thay đổi theo thời gian; code dùng nhiều selector dự phòng nhưng vẫn có thể cần cập nhật.
- Không hỗ trợ CAPTCHA, không vượt phòng chờ.
- Không có video/avatar, chia sẻ màn hình, tool calling, RAG, nhiều bot, deploy cloud.
- Bản chép lời do Gemini tạo (input/output transcription), không phải phụ đề của Zoom.
- API không có xác thực - chỉ dùng trong máy local.

## Cấu trúc thư mục

```
zoom-ai-bot/
├─ docker-compose.yml
├─ .env.example
├─ Makefile
├─ backend/
│  ├─ Dockerfile
│  ├─ entrypoint.sh          # PulseAudio ảo + Xvfb
│  ├─ requirements.txt
│  ├─ pytest.ini
│  ├─ app/
│  │  ├─ config.py           # pydantic-settings
│  │  ├─ zoom_url.py         # parse/validate link Zoom
│  │  ├─ zoom_join.py        # Playwright vào phòng
│  │  ├─ audio.py            # parec/pacat, ghi WAV, ngắt lời
│  │  ├─ gemini.py           # Gemini Live + resumption/compression
│  │  ├─ prompt.py           # system instruction + SilenceGate
│  │  ├─ manager.py          # vòng đời 1 bot / 1 cuộc họp
│  │  ├─ events.py           # hub SSE
│  │  ├─ api.py              # REST + SSE
│  │  └─ main.py             # FastAPI app
│  └─ tests/
└─ frontend/
   └─ src/
      ├─ app/                # Next.js App Router
      ├─ components/
      ├─ hooks/
      ├─ services/
      ├─ lib/
      └─ types/
```

## Dữ liệu & quyền riêng tư

- Âm thanh cuộc họp được gửi tới Gemini Live để xử lý.
- Bản ghi WAV và bản chép lời (JSONL trong bộ nhớ, chỉ final) nằm trong `./data` trên máy bạn; không có database.
- Không commit `.env` hay file bản ghi - `.gitignore` đã chặn.
