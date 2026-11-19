import { useEffect } from "react";
import { useBlocker } from "react-router-dom";
import { LEAVE_QUESTION, unsaved } from "@/lib/unsavedWorkStore";

/** The one guard: asks before leaving any form with unsaved changes. Signing out is never held up (the draft stays). */
export function UnsavedWorkGuard(): null {
  const blocker = useBlocker(({ currentLocation, nextLocation }) =>
    unsaved.size > 0 && currentLocation.pathname !== nextLocation.pathname && !nextLocation.pathname.startsWith("/login"));
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    if (window.confirm(LEAVE_QUESTION)) {
      unsaved.clear();
      blocker.proceed();
    } else {
      blocker.reset();
    }
  }, [blocker]);
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (unsaved.size === 0) return;
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);
  return null;
}
