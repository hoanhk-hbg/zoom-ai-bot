export type TranscriptRole = "user" | "model";

export interface TranscriptLine {
  id: string;
  role: TranscriptRole;
  text: string;
  final: boolean;
  interrupted?: boolean;
  at: string;
}

export interface AudioStats {
  captured_bytes: number;
  played_bytes: number;
  dropped_chunks: number;
  interruptions: number;
}

export interface GeminiStats {
  reconnects: number;
  sent_audio_chunks: number;
  dropped_audio_chunks: number;
}

export interface BotStatus {
  state: string;
  detail: string;
  error: string | null;
  meeting_url: string | null;
  web_url?: string;
  meeting_id?: string;
  display_name?: string | null;
  started_at: string | null;
  ended_at: string | null;
  record_path: string | null;
  audio: AudioStats | null;
  gemini: GeminiStats | null;
  gemini_configured: boolean;
  gate_open?: boolean | null;
}

export type ServerEvent =
  | { type: "status"; status: BotStatus }
  | {
      type: "transcript";
      role: TranscriptRole;
      text: string;
      final: boolean;
      interrupted?: boolean;
    }
  | { type: "gemini"; state: string; detail: string }
  | { type: "wake_word"; detail: string }
  | { type: "interrupted"; detail: string };

export type ConnectionState = "connecting" | "live" | "lost";
