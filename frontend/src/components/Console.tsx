"use client";

import { InviteForm } from "@/components/InviteForm";
import { SignalPanel } from "@/components/SignalPanel";
import { StatusPanel } from "@/components/StatusPanel";
import { Transcript } from "@/components/Transcript";
import { useBotConsole } from "@/hooks/useBotConsole";
import { isRunning } from "@/lib/format";

export function Console() {
  const {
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
    clearError,
  } = useBotConsole();

  const running = isRunning(status?.state);
  const duration = status?.started_at
    ? Math.max(
        0,
        Math.floor(
          ((status.ended_at ? Date.parse(status.ended_at) : now) - Date.parse(status.started_at)) /
            1000,
        ),
      )
    : 0;

  return (
    <div className="shell">
      <header className="rail">
        <div className="brand">
          <span className={`brand__mark${running ? " is-live" : ""}`} aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          <span className="brand__name">Zoom AI Bot</span>
          <span className="brand__sub mono">console</span>
        </div>
        <div className="rail__right">
          <span className={`sse sse--${connection}`}>
            <i aria-hidden="true" />
            {connection === "live"
              ? "SSE live"
              : connection === "connecting"
                ? "Connecting"
                : "SSE lost"}
          </span>
          <span className="rail__hint mono">1 bot · 1 meeting</span>
        </div>
      </header>

      <InviteForm
        busy={busy}
        running={running}
        error={error}
        onInvite={invite}
        onLeave={leave}
        onDismissError={clearError}
      />

      <div className="grid">
        <StatusPanel
          status={status}
          connection={connection}
          duration={duration}
          lastWake={lastWake}
          now={now}
        />
        <SignalPanel status={status} />
      </div>

      <Transcript lines={lines} partials={partials} />

      <footer className="foot">
        <span>Data stays on your machine · no database · only meeting audio goes to Gemini</span>
        <span className="mono">zoom-ai-bot · v0.1</span>
      </footer>
    </div>
  );
}
