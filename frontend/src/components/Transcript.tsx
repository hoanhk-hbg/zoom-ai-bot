"use client";

import { useEffect, useRef } from "react";

import { formatClock } from "@/lib/format";
import type { TranscriptLine, TranscriptRole } from "@/types";

interface TranscriptProps {
  lines: TranscriptLine[];
  partials: Partial<Record<TranscriptRole, string>>;
}

function TapeLine({ line }: { line: TranscriptLine }) {
  const isUser = line.role === "user";
  return (
    <div className={`tape__row tape__row--${line.role}`}>
      <div
        className={`tape__bubble${line.final ? "" : " is-partial"}${
          line.interrupted ? " is-interrupted" : ""
        }`}
      >
        <div className="tape__meta">
          <span>{isUser ? "Participant" : "AI assistant"}</span>
          {line.at ? <time>{formatClock(line.at)}</time> : <span>speaking…</span>}
        </div>
        <p className="tape__text">
          {line.text}
          {line.final ? null : <span className="caret" aria-hidden="true" />}
        </p>
        {line.interrupted ? <span className="tape__flag">interrupted</span> : null}
      </div>
    </div>
  );
}

export function Transcript({ lines, partials }: TranscriptProps) {
  const feed = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  function handleScroll() {
    const element = feed.current;
    if (!element) return;
    stick.current = element.scrollHeight - element.scrollTop - element.clientHeight < 120;
  }

  useEffect(() => {
    const element = feed.current;
    if (element && stick.current) element.scrollTop = element.scrollHeight;
  }, [lines, partials]);

  const empty = lines.length === 0 && !partials.user && !partials.model;

  return (
    <section className="panel tape" aria-labelledby="tape-title">
      <div className="panel__head">
        <span className="panel__index">04</span>
        <span className="panel__label" id="tape-title">
          Two-way transcript
        </span>
        <span className="panel__rule" />
        <div className="tape__legend" aria-hidden="true">
          <span className="tape__legend-item tape__legend-item--user">Participant</span>
          <span className="tape__legend-item tape__legend-item--model">AI assistant</span>
        </div>
      </div>

      <div className="tape__feed" ref={feed} onScroll={handleScroll}>
        <div className="tape__spine" aria-hidden="true" />
        {empty ? (
          <div className="tape__empty">
            <p>Nothing said yet.</p>
            <p className="tape__empty-sub">
              When the bot joins, what people say and how the assistant replies will appear
              here in real time.
            </p>
          </div>
        ) : null}
        {lines.map((line) => (
          <TapeLine key={line.id} line={line} />
        ))}
        {partials.user ? (
          <TapeLine
            line={{ id: "partial-user", role: "user", text: partials.user, final: false, at: "" }}
          />
        ) : null}
        {partials.model ? (
          <TapeLine
            line={{
              id: "partial-model",
              role: "model",
              text: partials.model,
              final: false,
              at: "",
            }}
          />
        ) : null}
      </div>
    </section>
  );
}
