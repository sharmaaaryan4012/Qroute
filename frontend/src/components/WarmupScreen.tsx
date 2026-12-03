"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { TopologySkeleton } from "@/components/TopologyGraph";
import {
  WARMUP_BUDGET_MS,
  WARMUP_EXPECTED_MS,
  type BackendWarmup,
} from "@/lib/useBackendWarmup";

const SKELETON_TITLES = [
  "Superconducting (16q)",
  "Trapped-Ion (16q)",
  "Neutral-Atom (16q)",
];

/** Below this, a fast answer just looks like a normal skeleton load. */
const QUIET_PERIOD_MS = 1_200;

function formatClock(ms: number): string {
  const total = Math.floor(ms / 1000);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function WarmupScreen({ warmup }: { warmup: BackendWarmup }) {
  const { status, elapsedMs, attempts, lastError, retry } = warmup;
  const failed = status === "failed";
  const showDetails = failed || elapsedMs >= QUIET_PERIOD_MS;
  const slow = elapsedMs > WARMUP_EXPECTED_MS;

  const [offline, setOffline] = useState(false);
  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  const progress = failed ? 1 : Math.min(elapsedMs / WARMUP_EXPECTED_MS, 0.95);

  const headerStatus = failed
    ? "SERVER OFFLINE"
    : showDetails
      ? `WAKING SERVER ${formatClock(elapsedMs)}`
      : "CONNECTING";

  let title: string;
  let body: string;
  if (failed) {
    title = "The compiler server did not respond";
    body = offline
      ? "Your device is offline. Reconnect to the internet and try again."
      : `No answer after ${WARMUP_BUDGET_MS / 60_000} minutes of trying. The server may be restarting. Try again in a minute.`;
  } else if (offline) {
    title = "Waiting for a connection";
    body = "Your device is offline. QRoute will keep trying and open as soon as you are back online.";
  } else {
    title = "Waking up the compiler server";
    body = slow
      ? "This is taking longer than usual. Still trying, and the dashboard will open the moment the server answers."
      : "QRoute compiles circuits on a server that sleeps after 15 minutes without visitors. Waking it usually takes under a minute, and the dashboard opens on its own once it answers.";
  }

  return (
    <div className="min-h-screen bg-[#0b0c0e] text-[#e6e8ec] px-3 py-3 sm:px-6 sm:py-4 lg:px-8 overflow-x-hidden">
      <div className="mx-auto max-w-7xl border border-[#23262c] bg-[#111317] divide-y divide-[#23262c]">
        <header className="flex h-11 items-center justify-between gap-3 px-4">
          <Link
            href="/"
            className="flex self-stretch items-center gap-2.5 min-w-0 whitespace-nowrap group"
          >
            <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-[2px] border border-[#23262c] bg-[#0b0c0e] font-mono text-xs font-semibold text-[#e6e8ec] group-hover:border-[#343944] group-hover:bg-[#181b20]">
              Q
            </span>
            <span className="text-sm font-semibold tracking-tight text-[#e6e8ec]">
              QRoute
            </span>
            <span className="hidden sm:inline font-mono text-xs text-[#343944]">/</span>
            <span className="hidden sm:inline font-mono text-[11px] uppercase tracking-widest text-[#7d8590]">
              CROSS-MODALITY EDA
            </span>
          </Link>
          <div className="flex items-center gap-3 shrink-0">
            <span className="font-mono text-[10px] sm:text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590] whitespace-nowrap">
              {headerStatus}
            </span>
            <span className="hidden md:block h-3.5 w-px bg-[#23262c]" aria-hidden="true" />
            <a
              href="https://www.saaryan.com"
              target="_blank"
              rel="noopener noreferrer"
              className="hidden md:inline-flex items-center gap-1 font-mono text-xs text-[#7d8590] hover:text-[#e6e8ec] transition-colors whitespace-nowrap"
            >
              <span aria-hidden="true">&larr;</span>
              <span>saaryan.com</span>
            </a>
          </div>
        </header>

        <section
          role="status"
          aria-live="polite"
          className="bg-[#0e1014] px-4 py-6 sm:py-8"
        >
          {showDetails ? (
            <div className="max-w-xl">
              <div className="mb-2 font-mono text-[11px] uppercase tracking-wider text-[#7d8590]">
                {failed ? "CONNECTION FAILED" : "API WARM-UP"}
              </div>
              <h1 className="text-base sm:text-lg font-semibold tracking-tight text-[#e6e8ec]">
                {title}
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-[#7d8590]">{body}</p>

              <div
                className="mt-5 h-[2px] w-full bg-[#1a1d24]"
                role="progressbar"
                aria-label="Server warm-up progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progress * 100)}
              >
                <div
                  className={`h-full transition-[width] duration-300 ease-linear ${
                    failed ? "bg-[#f87171]" : "bg-[#e6e8ec]"
                  }`}
                  style={{ width: `${progress * 100}%` }}
                />
              </div>

              <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 font-mono text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590]">
                <div className="flex gap-2">
                  <dt>ELAPSED</dt>
                  <dd className="text-[#e6e8ec]">{formatClock(elapsedMs)}</dd>
                </div>
                <div className="flex gap-2">
                  <dt>ATTEMPT</dt>
                  <dd className="text-[#e6e8ec]">{attempts}</dd>
                </div>
                <div className="flex gap-2">
                  <dt>CHECK</dt>
                  <dd className="text-[#e6e8ec] normal-case">GET /health</dd>
                </div>
              </dl>

              {failed && (
                <div className="mt-5 pt-4 border-t border-[#23262c]">
                  {lastError && (
                    <p className="mb-3 font-mono text-xs text-[#f87171] break-words">
                      Last error: {lastError}
                    </p>
                  )}
                  <button
                    type="button"
                    onClick={retry}
                    className="inline-flex min-h-11 items-center justify-center rounded-[2px] border border-[#343944] bg-[#181b20] px-4 font-mono text-xs text-[#e6e8ec] hover:bg-[#20242b] transition-colors cursor-pointer"
                  >
                    Try again
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="max-w-xl space-y-3" aria-label="Connecting to the compiler server">
              <div className="h-3 w-24 bg-[#1a1d24] animate-pulse" />
              <div className="h-5 w-64 max-w-full bg-[#1a1d24] animate-pulse" />
              <div className="h-3 w-full bg-[#1a1d24] animate-pulse" />
              <div className="h-3 w-4/5 bg-[#1a1d24] animate-pulse" />
            </div>
          )}
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-3 divide-y lg:divide-y-0 lg:divide-x divide-[#23262c]" aria-hidden="true">
          {SKELETON_TITLES.map((title) => (
            <TopologySkeleton key={title} title={title} />
          ))}
        </div>
      </div>
    </div>
  );
}
