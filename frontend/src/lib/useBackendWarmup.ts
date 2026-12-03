"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { pingHealth } from "./api";

export type WarmupStatus = "connecting" | "ready" | "failed";

/** Give up after this long. Render free instances usually wake in under a minute. */
export const WARMUP_BUDGET_MS = 120_000;
/** Typical wake time, used to scale the progress bar. */
export const WARMUP_EXPECTED_MS = 60_000;

const ATTEMPT_TIMEOUT_MS = 30_000;
const RETRY_DELAY_MS = 2_000;

export interface BackendWarmup {
  status: WarmupStatus;
  elapsedMs: number;
  attempts: number;
  lastError: string | null;
  retry: () => void;
}

/**
 * Polls GET /health until the backend answers, so a cold-starting server
 * shows a status screen instead of a dashboard that looks broken.
 */
export function useBackendWarmup(): BackendWarmup {
  const [runId, setRunId] = useState(0);
  const [status, setStatus] = useState<WarmupStatus>("connecting");
  const startedAtRef = useRef(0);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [attempts, setAttempts] = useState(0);
  const [lastError, setLastError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const start = Date.now();
    startedAtRef.current = start;

    async function poll() {
      let attempt = 0;
      while (!cancelled) {
        const remaining = WARMUP_BUDGET_MS - (Date.now() - start);
        if (remaining <= 0) break;
        attempt += 1;
        setAttempts(attempt);
        try {
          await pingHealth(Math.min(ATTEMPT_TIMEOUT_MS, remaining));
          if (!cancelled) setStatus("ready");
          return;
        } catch (err) {
          if (cancelled) return;
          setLastError(err instanceof Error ? err.message : "Health check failed.");
        }
        await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
      }
      if (!cancelled) setStatus("failed");
    }

    poll();
    return () => {
      cancelled = true;
    };
  }, [runId]);

  useEffect(() => {
    if (status !== "connecting") return;
    const tick = setInterval(() => setElapsedMs(Date.now() - startedAtRef.current), 250);
    return () => clearInterval(tick);
  }, [status, runId]);

  const retry = useCallback(() => {
    setStatus("connecting");
    setElapsedMs(0);
    setAttempts(0);
    setLastError(null);
    setRunId((id) => id + 1);
  }, []);

  // Phones pause timers while the screen is locked or the tab is hidden, so a
  // warm-up can run out of budget in the background. Start over on return.
  useEffect(() => {
    if (status !== "failed") return;
    const onVisible = () => {
      if (document.visibilityState === "visible") retry();
    };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", retry);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", retry);
    };
  }, [status, retry]);

  return { status, elapsedMs, attempts, lastError, retry };
}
