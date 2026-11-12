/**
 * The warning before an idle sign-out (SRS FR1.7, PLAN step 2.5). It counts down the time left and offers to keep the
 * session; doing nothing signs the user out when it reaches zero.
 */
interface IdleWarningProps {
  secondsLeft: number;
  idleMinutes: number;
  onStay: () => void;
  onSignOut: () => void;
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

export function IdleWarning({ secondsLeft, idleMinutes, onStay, onSignOut }: IdleWarningProps) {
  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-[#2E3645]/40 px-4" role="presentation">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="idle-warning-title"
        aria-describedby="idle-warning-text"
        className="w-full max-w-md rounded-2xl border border-white/70 bg-white p-6 text-[#2E3645] shadow-2xl"
      >
        <h2 id="idle-warning-title" className="text-lg font-semibold">
          You will be signed out in <span data-testid="idle-countdown">{clock(Math.max(0, secondsLeft))}</span>
        </h2>
        <p id="idle-warning-text" className="mt-2 text-sm text-[#3F4758]">
          There has been no activity for a while. For the safety of the records, Ovulite signs you out after{" "}
          {idleMinutes} minute{idleMinutes === 1 ? "" : "s"} without activity.
        </p>
        <div className="mt-5 flex justify-end gap-3">
          <button
            type="button"
            onClick={onSignOut}
            className="rounded-full border border-[#94A9BE] px-4 py-2 text-sm font-semibold text-[#2E3645] hover:bg-[#EAF1F1]"
          >
            Sign out
          </button>
          <button
            id="staySignedIn"
            type="button"
            autoFocus
            onClick={onStay}
            className="rounded-full bg-[#2E3645] px-4 py-2 text-sm font-semibold text-[#EAF1F1] hover:bg-[#262D3A]"
          >
            Stay signed in
          </button>
        </div>
      </div>
    </div>
  );
}
