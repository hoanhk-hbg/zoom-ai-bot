#!/usr/bin/env bash
# Dựng PulseAudio ảo + Xvfb rồi chạy FastAPI/bot.
set -euo pipefail

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/runtime-bot}"
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"

# Dọn socket/pid cũ từ lần chạy trước.
rm -rf /tmp/pulse-* "$XDG_RUNTIME_DIR/pulse"

# Chạy PulseAudio nền ở user mode (container chạy bằng user "bot", không phải root).
pulseaudio --daemonize=yes --exit-idle-time=-1 --disallow-exit --log-target=stderr

for _ in $(seq 1 50); do
  if pactl info >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

if ! pactl info >/dev/null 2>&1; then
  echo '{"event":"pulseaudio_start_failed","level":"error"}' >&2
  exit 1
fi

# Loa ảo: Chromium phát âm thanh cuộc họp vào đây; audio_bridge đọc monitor.
pactl load-module module-null-sink \
  sink_name=zoom_out sink_properties=device.description=Zoom_Out >/dev/null

# Mic ảo: audio_bridge phát giọng bot vào sink này; Chromium đọc qua source remap.
pactl load-module module-null-sink \
  sink_name=bot_voice sink_properties=device.description=Bot_Voice >/dev/null
pactl load-module module-remap-source \
  master=bot_voice.monitor source_name=bot_mic \
  source_properties=device.description=Bot_Mic >/dev/null

pactl set-default-sink zoom_out
pactl set-default-source bot_mic

# Màn hình ảo cho Chromium chạy headed (ổn định hơn với WebRTC/Zoom Web Client).
if [ -z "${DISPLAY:-}" ]; then
  export DISPLAY=:99
  Xvfb :99 -screen 0 1280x720x24 -nolisten tcp >/dev/null 2>&1 &
  sleep 0.5
fi

exec "$@"
