"use client";

import { FormEvent, useState } from "react";

interface InviteFormProps {
  busy: boolean;
  running: boolean;
  error: string | null;
  onInvite: (meetingUrl: string, passcode: string) => void;
  onLeave: () => void;
  onDismissError: () => void;
}

export function InviteForm({
  busy,
  running,
  error,
  onInvite,
  onLeave,
  onDismissError,
}: InviteFormProps) {
  const [meetingUrl, setMeetingUrl] = useState("");
  const [passcode, setPasscode] = useState("");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!meetingUrl.trim() || busy || running) return;
    onInvite(meetingUrl.trim(), passcode.trim());
  }

  return (
    <section className="panel invite" aria-labelledby="invite-title">
      <div className="panel__head">
        <span className="panel__index">01</span>
        <span className="panel__label">Connect</span>
        <span className="panel__rule" />
      </div>

      <h1 id="invite-title" className="invite__title">
        Bring the bot into the meeting.
      </h1>
      <p className="invite__sub">
        Paste a Zoom link. The bot joins as a participant, listens to everyone, and answers out
        loud.
      </p>

      <form className="invite__form" onSubmit={handleSubmit}>
        <label className="field">
          <span className="field__label">Meeting link</span>
          <span className="field__row">
            <span className="field__prompt" aria-hidden="true">
              $
            </span>
            <input
              className="field__input"
              type="text"
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              placeholder="https://zoom.us/j/12345678901?pwd=..."
              value={meetingUrl}
              onChange={(event) => setMeetingUrl(event.target.value)}
              disabled={running}
              aria-describedby="invite-hint"
            />
          </span>
        </label>

        <div className="invite__actions">
          <button
            className="btn btn--primary"
            type="submit"
            disabled={busy || running || !meetingUrl.trim()}
          >
            {busy ? "Working…" : running ? "Bot is in the meeting" : "Invite bot"}
          </button>
          <button
            className="btn btn--danger"
            type="button"
            onClick={onLeave}
            disabled={busy || !running}
          >
            Leave meeting
          </button>
        </div>
      </form>

      <p id="invite-hint" className="invite__hint">
        Only <code>zoom.us</code> or <code>zoom.com</code> links. The bot joins through the Zoom
        Web Client, so Zoom does not need to be installed.
      </p>

      <details className="invite__more">
        <summary>
          Link without <code>?pwd=</code>? Enter the meeting passcode
        </summary>
        <label className="field field--small">
          <span className="field__label">Passcode (optional)</span>
          <span className="field__row">
            <input
              className="field__input"
              type="password"
              autoComplete="off"
              value={passcode}
              onChange={(event) => setPasscode(event.target.value)}
              disabled={running}
            />
          </span>
        </label>
      </details>

      {error ? (
        <div className="alert" role="alert">
          <span className="alert__code">Error</span>
          <span className="alert__text">{error}</span>
          <button
            className="alert__close"
            type="button"
            onClick={onDismissError}
            aria-label="Dismiss"
          >
            ×
          </button>
        </div>
      ) : null}
    </section>
  );
}
