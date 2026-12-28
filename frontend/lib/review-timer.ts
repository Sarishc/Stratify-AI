import { useCallback, useEffect, useRef } from "react";
import { api } from "./api";

const IDLE_MS = 60_000;

/** Counts the seconds someone really works on a document: page visible, and something touched in the last minute. */
export function useReviewTimer(id: string, open: boolean) {
  const ms = useRef(0);
  const flush = useCallback(async () => {
    // A quick look counts as one second, so that fast approvals are measured too.
    const spent = ms.current ? Math.min(900, Math.max(1, Math.round(ms.current / 1000))) : 0;
    ms.current = 0;
    // Only feeds the value report. A lost count must never get in the way of the work.
    if (spent > 0) await api(`/documents/${id}/review-time`, { body: { seconds: spent }, keepalive: true }).catch(() => undefined);
  }, [id]);

  useEffect(() => {
    if (!open) return;
    let last = Date.now();
    let counted = last;
    const touched = () => { last = Date.now(); };
    const hidden = () => { if (document.visibilityState === "hidden") void flush(); };
    const events = ["pointermove", "pointerdown", "keydown", "wheel", "touchstart"] as const;
    events.forEach((e) => addEventListener(e, touched, { passive: true }));
    document.addEventListener("visibilitychange", hidden);
    const tick = setInterval(() => {
      const now = Date.now();
      // A sleeping computer makes one long step: it is not work.
      if (document.visibilityState === "visible" && now - last < IDLE_MS && now - counted < 5000) ms.current += now - counted;
      counted = now;
    }, 250);
    return () => {
      clearInterval(tick);
      events.forEach((e) => removeEventListener(e, touched));
      document.removeEventListener("visibilitychange", hidden);
      void flush();
    };
  }, [open, flush]);
  return flush;
}
