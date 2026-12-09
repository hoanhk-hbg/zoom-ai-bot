FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    XDG_RUNTIME_DIR=/tmp/runtime-bot \
    PYTHONPATH=/app \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Thư viện hệ thống cho PulseAudio, Xvfb và ffmpeg (xử lý WAV mẫu).
RUN apt-get update && apt-get install -y --no-install-recommends \
    pulseaudio \
    pulseaudio-utils \
    xvfb \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# User thường: PulseAudio ở user mode (chạy root sẽ bị từ chối).
RUN useradd --create-home --uid 1000 --shell /bin/bash bot

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright

COPY entrypoint.sh /app/entrypoint.sh
COPY app /app/app

RUN chmod +x /app/entrypoint.sh \
    && mkdir -p /tmp/runtime-bot \
    && chown -R bot:bot /app /tmp/runtime-bot

USER bot

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
