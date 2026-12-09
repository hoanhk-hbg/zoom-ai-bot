"use client";

import { useCallback, useEffect, useState } from "react";

import { eventsUrl, getStatus, getTranscript, inviteBot, leaveBot } from "@/services/api";
import type {
  BotStatus,
  ConnectionState,
  ServerEvent,
  TranscriptLine,
  TranscriptRole,
} from "@/types";

let lineSequence = 0;
function nextId(): string {
  lineSequence += 1;
  return `${Date.now()}-${lineSequence}`;
}

export function useBotConsole() {
  const [status, setStatus] = useState<BotStatus | null>(null);
  const [lines, setLines] = useState<TranscriptLine[]>([]);
  const [partials, setPartials] = useState<Partial<Record<TranscriptRole, string>>>({});
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lastWake, setLastWake] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    let cancelled = false;
    getStatus()
      .then((next) => {
        if (!cancelled) setStatus(next);
      })
      .catch(() => {});
    getTranscript()
      .then((rows) => {
        if (cancelled) return;
        setLines(
          rows.slice(-500).map((row) => ({
            id: nextId(),
            role: row.role,
            text: row.text,
            final: true,
            interrupted: row.interrupted,
            at: new Date().toISOString(),
          })),
        );
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const source = new EventSource(eventsUrl());
    source.onopen = () => setConnection("live");
    source.onerror = () => setConnection("lost");
    source.onmessage = (message) => {
      let event: ServerEvent;
      try {
        event = JSON.parse(message.data) as ServerEvent;
      } catch {
        return;
      }
      if (event.type === "status") {
        setStatus(event.status);
        setConnection("live");
      } else if (event.type === "transcript") {
        if (event.final) {
          setLines((prev) => [
            ...prev.slice(-499),
            {
              id: nextId(),
              role: event.role,
              text: event.text,
              final: true,
              interrupted: event.interrupted,
              at: new Date().toISOString(),
            },
          ]);
          setPartials((prev) => ({ ...prev, [event.role]: "" }));
        } else {
          setPartials((prev) => ({ ...prev, [event.role]: event.text }));
        }
      } else if (event.type === "wake_word") {
        setLastWake(Date.now());
      }
    };
    return () => source.close();
  }, []);

  useEffect(() => {
    const id = window.setInterval(() => {
      getStatus()
        .then(setStatus)
        .catch(() => {});
    }, 2000);
    return () => window.clearInterval(id);
  }, []);

  const invite = useCallback(async (meetingUrl: string, passcode: string) => {
    setBusy(true);
    setError(null);
    try {
      setStatus(await inviteBot(meetingUrl, passcode));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, []);

  const leave = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setStatus(await leaveBot());
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, []);

  return {
    status,
    lines,
    partials,
    connection,
    error,
    busy,
    lastWake,
    now,
    invite,
    leave,
    clearError: () => setError(null),
  };
}
