import type { BotStatus, TranscriptLine } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return typeof body?.detail === "string" ? body.detail : `HTTP ${response.status}`;
  } catch {
    return `HTTP ${response.status}`;
  }
}

export async function getStatus(): Promise<BotStatus> {
  const response = await fetch(`${API_BASE}/api/status`, { cache: "no-store" });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export async function getTranscript(): Promise<TranscriptLine[]> {
  const response = await fetch(`${API_BASE}/api/transcript`, { cache: "no-store" });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export async function inviteBot(meetingUrl: string, passcode: string): Promise<BotStatus> {
  const response = await fetch(`${API_BASE}/api/bot/join`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ meeting_url: meetingUrl, passcode: passcode || null }),
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export async function leaveBot(): Promise<BotStatus> {
  const response = await fetch(`${API_BASE}/api/bot/leave`, { method: "POST" });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export function eventsUrl(): string {
  return `${API_BASE}/api/events`;
}

export function recentAudioUrl(seconds = 10): string {
  return `${API_BASE}/api/audio/recent.wav?seconds=${seconds}`;
}

export function latestRecordingUrl(): string {
  return `${API_BASE}/api/recordings/latest`;
}
