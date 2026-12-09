export function formatDuration(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const seconds = safe % 60;
  return [hours, minutes, seconds].map((value) => String(value).padStart(2, "0")).join(":");
}

export function formatClock(iso: string | null | undefined): string {
  if (!iso) return "--:--:--";
  return new Date(iso).toLocaleTimeString("vi-VN", { hour12: false });
}

export type Tone = "idle" | "live" | "warn" | "error";

export const STATE_LABELS: Record<string, { label: string; tone: Tone }> = {
  idle: { label: "Ready", tone: "idle" },
  starting: { label: "Starting", tone: "warn" },
  joining: { label: "Joining meeting", tone: "warn" },
  waiting_room: { label: "Waiting for host", tone: "warn" },
  in_meeting: { label: "In meeting", tone: "live" },
  listening_only: { label: "Listening only", tone: "live" },
  ended: { label: "Left meeting", tone: "idle" },
  error: { label: "Error", tone: "error" },
};

export function stateInfo(state: string | undefined): { label: string; tone: Tone } {
  if (!state) return { label: "Loading", tone: "idle" };
  return STATE_LABELS[state] ?? { label: state, tone: "warn" };
}

export function isRunning(state: string | undefined): boolean {
  if (!state) return false;
  return !["idle", "ended", "error"].includes(state);
}
