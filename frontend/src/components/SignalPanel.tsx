"use client";

import { useEffect, useRef, useState } from "react";

import { latestRecordingUrl, recentAudioUrl } from "@/services/api";
import type { BotStatus } from "@/types";

const SEGMENTS = 14;
const INPUT_FULL_SCALE = 16_000 * 2; // 16 kHz, 16-bit mono
const OUTPUT_FULL_SCALE = 24_000 * 2; // 24 kHz, 16-bit mono

interface Rates {
  input: number;
  output: number;
}

function Meter({
  label,
  value,
  fullScale,
  tone,
}: {
  label: string;
  value: number;
  fullScale: number;
  tone: "jade" | "amber";
}) {
  const ratio = Math.min(1, Math.max(0, value / fullScale));
  const lit = Math.round(Math.sqrt(ratio) * SEGMENTS);
  return (
    <div className={`meter meter--${tone}`}>
      <span className="meter__label mono">{label}</span>
      <span className="meter__track" aria-hidden="true">
        {Array.from({ length: SEGMENTS }, (_, index) => (
          <i key={index} className={index < lit ? "is-on" : ""} />
        ))}
      </span>
      <span className="meter__value mono">{(value / 1024).toFixed(1)} KB/s</span>
    </div>
  );
}

export function SignalPanel({ status }: { status: BotStatus | null }) {
  const audio = status?.audio ?? null;
  const gemini = status?.gemini ?? null;
  const [rates, setRates] = useState<Rates>({ input: 0, output: 0 });
  const previous = useRef<{ at: number; input: number; output: number } | null>(null);

  useEffect(() => {
    if (!audio) {
      previous.current = null;
      setRates({ input: 0, output: 0 });
      return;
    }
    const at = performance.now();
    const prev = previous.current;
    if (prev) {
      const elapsed = Math.max((at - prev.at) / 1000, 0.5);
      setRates({
        input: Math.max(0, (audio.captured_bytes - prev.input) / elapsed),
        output: Math.max(0, (audio.played_bytes - prev.output) / elapsed),
      });
    }
    previous.current = { at, input: audio.captured_bytes, output: audio.played_bytes };
  }, [audio]);

  return (
    <section className="panel signal" aria-labelledby="signal-title">
      <div className="panel__head">
        <span className="panel__index">03</span>
        <span className="panel__label" id="signal-title">
          Signal
        </span>
        <span className="panel__rule" />
      </div>

      <div className="signal__meters">
        <Meter label="IN" value={rates.input} fullScale={INPUT_FULL_SCALE} tone="jade" />
        <Meter label="OUT" value={rates.output} fullScale={OUTPUT_FULL_SCALE} tone="amber" />
      </div>

      <dl className="signal__counters">
        <div>
          <dt>Interruptions</dt>
          <dd className="mono">{audio?.interruptions ?? 0}</dd>
        </div>
        <div>
          <dt>Dropped chunks</dt>
          <dd className="mono">{audio?.dropped_chunks ?? 0}</dd>
        </div>
        <div>
          <dt>Gemini reconnects</dt>
          <dd className="mono">{gemini?.reconnects ?? 0}</dd>
        </div>
        <div>
          <dt>Audio to Gemini</dt>
          <dd className="mono">{gemini?.sent_audio_chunks ?? 0}</dd>
        </div>
      </dl>

      <div className="signal__record">
        <span className="signal__record-label mono">RECORDING</span>
        {status?.record_path ? (
          <div className="signal__record-links">
            <a href={recentAudioUrl(10)} target="_blank" rel="noreferrer">
              Listen to last 10s ↗
            </a>
            <a href={latestRecordingUrl()} target="_blank" rel="noreferrer">
              Download full WAV ↗
            </a>
          </div>
        ) : (
          <span className="signal__record-empty">No recording yet.</span>
        )}
      </div>
    </section>
  );
}
