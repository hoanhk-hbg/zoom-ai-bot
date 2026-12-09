import { formatDuration, stateInfo } from "@/lib/format";
import type { BotStatus, ConnectionState } from "@/types";

interface StatusPanelProps {
  status: BotStatus | null;
  connection: ConnectionState;
  duration: number;
  lastWake: number | null;
  now: number;
}

const CONNECTION_LABELS: Record<ConnectionState, string> = {
  connecting: "connecting",
  live: "live",
  lost: "disconnected",
};

export function StatusPanel({ status, connection, duration, lastWake, now }: StatusPanelProps) {
  const info = stateInfo(status?.state);
  const wakeFresh = lastWake !== null && now - lastWake < 10_000;

  return (
    <section className="panel status" aria-labelledby="status-title">
      <div className="panel__head">
        <span className="panel__index">02</span>
        <span className="panel__label" id="status-title">
          Status
        </span>
        <span className="panel__rule" />
      </div>

      <div className="status__main">
        <span
          className={`lamp lamp--${info.tone}${info.tone === "warn" ? " is-pulsing" : ""}`}
          aria-hidden="true"
        />
        <div>
          <div className="status__state" aria-live="polite">
            {info.label}
          </div>
          <p className="status__detail">{status?.detail ?? "Loading status…"}</p>
          {status?.error ? (
            <a
              className="status__debug"
              href="/api/debug/screenshot"
              target="_blank"
              rel="noreferrer"
            >
              View bot screenshot ↗
            </a>
          ) : null}
        </div>
      </div>

      <dl className="status__meta">
        <div>
          <dt>Duration</dt>
          <dd className="mono">{formatDuration(duration)}</dd>
        </div>
        <div>
          <dt>Meeting ID</dt>
          <dd className="mono">{status?.meeting_id ?? "—"}</dd>
        </div>
        <div>
          <dt>SSE connection</dt>
          <dd
            className={`mono tone--${
              connection === "live" ? "live" : connection === "lost" ? "error" : "warn"
            }`}
          >
            {CONNECTION_LABELS[connection]}
          </dd>
        </div>
        <div>
          <dt>Gemini</dt>
          <dd className="mono">{status?.gemini_configured ? "configured" : "no key"}</dd>
        </div>
      </dl>

      <div className="status__chips">
        <span className={`chip${wakeFresh ? " chip--wake" : ""}`}>
          {wakeFresh ? "Bot is being called" : "Waiting for wake word"}
        </span>
        {status?.gate_open != null ? (
          <span className="chip chip--ghost">
            Gate {status.gate_open ? "open" : "closed"}
          </span>
        ) : null}
        {status?.meeting_url ? (
          <span className="chip chip--ghost" title={status.meeting_url}>
            {status.meeting_url.replace(/^https?:\/\//, "").slice(0, 46)}
          </span>
        ) : null}
      </div>
    </section>
  );
}
