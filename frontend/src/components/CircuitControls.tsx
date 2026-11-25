"use client";

import { useState } from "react";
import type { BenchmarkInfo, RoutingStrategy } from "@/lib/types";

interface CircuitControlsProps {
  benchmarks: BenchmarkInfo[];
  activePresetId: string | null;
  strategy: RoutingStrategy;
  qasm: string;
  isCompiling: boolean;
  compileDurationMs: number | null;
  error: string | null;
  onResetDefault: () => void;
  onSelectPreset: (benchmarkId: string) => void;
  onChangeStrategy: (strategy: RoutingStrategy) => void;
  onChangeQasm: (qasm: string) => void;
  onCompileQasm: () => void;
}

const PRESET_ORDER = ["qft_5", "ghz_10", "qaoa_6", "grover_4"];

const PRESET_LABELS: Record<string, string> = {
  qft_5: "5q QFT",
  ghz_10: "10q GHZ",
  qaoa_6: "6q QAOA",
  grover_4: "4q Grover",
};

export function CircuitControls({
  benchmarks,
  activePresetId,
  strategy,
  qasm,
  isCompiling,
  compileDurationMs,
  error,
  onResetDefault,
  onSelectPreset,
  onChangeStrategy,
  onChangeQasm,
  onCompileQasm,
}: CircuitControlsProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const primaryPresets = PRESET_ORDER.map((id) => {
    const match = benchmarks.find((b) => b.id === id);
    return {
      id,
      label: match?.name || PRESET_LABELS[id] || id,
      description: match?.description || "",
    };
  });

  const activeLabel =
    primaryPresets.find((p) => p.id === activePresetId)?.label ?? "Custom QASM";

  const statusText = isCompiling
    ? "COMPILING..."
    : compileDurationMs !== null && !error
      ? `COMPILED ${compileDurationMs.toFixed(1)} MS`
      : "READY";

  return (
    <header className="bg-[#111317]">
      {/* Row 1: Brand & Navigation Bar */}
      <div className="flex h-11 items-center justify-between gap-3 border-b border-[#23262c] px-4">
        {/* Left: Clickable [Q] QRoute / CROSS-MODALITY EDA inline */}
        <button
          type="button"
          onClick={onResetDefault}
          title="Reset to default 5q QFT benchmark"
          className="flex items-center gap-2.5 text-left cursor-pointer group min-w-0 whitespace-nowrap"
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
        </button>

        {/* Right (Desktop): Status + Hairline + saaryan.com */}
        <div className="hidden md:flex items-center gap-3 shrink-0">
          <span className="font-mono text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590] whitespace-nowrap">
            {statusText}
          </span>
          <span className="h-3.5 w-px bg-[#23262c]" aria-hidden="true" />
          <a
            href="https://www.saaryan.com"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-mono text-xs text-[#7d8590] hover:text-[#e6e8ec] transition-colors whitespace-nowrap"
          >
            <span aria-hidden="true">&larr;</span>
            <span>saaryan.com</span>
          </a>
        </div>

        {/* Right (Mobile < md): Compact status + Drawer Toggle */}
        <div className="flex md:hidden items-center gap-2.5 shrink-0">
          <span className="font-mono text-[10px] uppercase tracking-wider tabular-nums text-[#7d8590] whitespace-nowrap">
            {isCompiling
              ? "RUN"
              : compileDurationMs !== null && !error
                ? `${compileDurationMs.toFixed(0)}MS`
                : ""}
          </span>
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-expanded={mobileMenuOpen}
            aria-label="Toggle compiler controls"
            className="rounded-[2px] border border-[#23262c] bg-[#0b0c0e] px-2.5 py-1 font-mono text-xs text-[#e6e8ec] hover:bg-[#181b20] cursor-pointer whitespace-nowrap"
          >
            <span className="truncate max-w-24 inline-block align-middle">
              {activeLabel}
            </span>
            <span className="ml-1.5 text-[#7d8590]">
              {mobileMenuOpen ? "[X]" : "[=]"}
            </span>
          </button>
        </div>
      </div>

      {/* Row 2: Compiler Workbench Bar (Desktop md+) */}
      <div className="hidden md:flex min-h-[44px] flex-wrap lg:flex-nowrap items-stretch justify-between gap-x-4 gap-y-0 bg-[#0e1014] px-4">
        {/* Left: CIRCUIT label + 4 single-line preset tabs */}
        <nav
          aria-label="Benchmark circuits"
          className="flex items-stretch min-h-[44px] shrink-0"
        >
          <span className="flex items-center pr-3 font-mono text-[11px] uppercase tracking-wider text-[#7d8590] whitespace-nowrap">
            CIRCUIT
          </span>
          <div className="flex items-stretch">
            {primaryPresets.map((preset) => {
              const isActive = activePresetId === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  title={preset.description}
                  disabled={isCompiling}
                  onClick={() => onSelectPreset(preset.id)}
                  className={`flex items-center px-3.5 font-mono text-xs tabular-nums whitespace-nowrap border-b transition-colors cursor-pointer disabled:opacity-50 ${
                    isActive
                      ? "border-[#e6e8ec] text-[#e6e8ec] bg-[#181b20]"
                      : "border-transparent text-[#7d8590] hover:text-[#e6e8ec] hover:bg-[#181b20]"
                  }`}
                >
                  {preset.label}
                </button>
              );
            })}
          </div>
        </nav>

        {/* Right: ROUTER label + Greedy | Lookahead toggle + Edit OpenQASM */}
        <div className="flex items-center gap-3 min-h-[44px] shrink-0">
          <div className="flex items-center gap-2">
            <span className="font-mono text-[11px] uppercase tracking-wider text-[#7d8590] whitespace-nowrap">
              ROUTER
            </span>
            <div className="inline-flex h-7 border border-[#23262c] bg-[#0b0c0e] rounded-[2px]">
              <button
                type="button"
                disabled={isCompiling}
                onClick={() => onChangeStrategy("greedy")}
                className={`px-2.5 font-mono text-xs whitespace-nowrap border-b transition-colors cursor-pointer ${
                  strategy === "greedy"
                    ? "border-[#e6e8ec] bg-[#181b20] text-[#e6e8ec]"
                    : "border-transparent text-[#7d8590] hover:text-[#e6e8ec] hover:bg-[#181b20]"
                }`}
              >
                Greedy
              </button>
              <button
                type="button"
                disabled={isCompiling}
                onClick={() => onChangeStrategy("lookahead")}
                className={`px-2.5 font-mono text-xs whitespace-nowrap border-l border-[#23262c] border-b transition-colors cursor-pointer ${
                  strategy === "lookahead"
                    ? "border-[#e6e8ec] bg-[#181b20] text-[#e6e8ec]"
                    : "border-transparent text-[#7d8590] hover:text-[#e6e8ec] hover:bg-[#181b20]"
                }`}
              >
                Lookahead (SABRE)
              </button>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setDrawerOpen((prev) => !prev)}
            aria-expanded={drawerOpen}
            className={`h-7 rounded-[2px] border px-3 font-mono text-xs whitespace-nowrap transition-colors cursor-pointer ${
              drawerOpen
                ? "border-[#343944] bg-[#181b20] text-[#e6e8ec]"
                : "border-[#23262c] bg-[#0b0c0e] text-[#e6e8ec] hover:bg-[#181b20] hover:border-[#343944]"
            }`}
          >
            Edit OpenQASM {drawerOpen ? "[-]" : "[+]"}
          </button>
        </div>
      </div>

      {/* Mobile Controls Drawer (< md) */}
      {mobileMenuOpen && (
        <div className="md:hidden border-t border-[#23262c] px-4 py-3 space-y-3 bg-[#0e1014]">
          <div>
            <span className="block text-[11px] font-mono uppercase tracking-wider text-[#7d8590] mb-1.5">
              CIRCUIT
            </span>
            <div className="grid grid-cols-2 border border-[#23262c] divide-x divide-y divide-[#23262c]">
              {primaryPresets.map((preset) => {
                const isActive = activePresetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    disabled={isCompiling}
                    onClick={() => {
                      onSelectPreset(preset.id);
                      setMobileMenuOpen(false);
                    }}
                    className={`px-3 py-2 font-mono text-xs tabular-nums whitespace-nowrap transition-colors cursor-pointer disabled:opacity-50 ${
                      isActive
                        ? "bg-[#181b20] text-[#e6e8ec] border-b border-b-[#e6e8ec]"
                        : "bg-[#111317] text-[#7d8590] hover:text-[#e6e8ec]"
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <span className="block text-[11px] font-mono uppercase tracking-wider text-[#7d8590] mb-1.5">
              ROUTER
            </span>
            <div className="grid grid-cols-2 border border-[#23262c] divide-x divide-[#23262c]">
              <button
                type="button"
                disabled={isCompiling}
                onClick={() => onChangeStrategy("greedy")}
                className={`px-2.5 py-1.5 font-mono text-xs whitespace-nowrap cursor-pointer ${
                  strategy === "greedy"
                    ? "bg-[#181b20] text-[#e6e8ec] border-b border-b-[#e6e8ec]"
                    : "bg-[#111317] text-[#7d8590]"
                }`}
              >
                Greedy
              </button>
              <button
                type="button"
                disabled={isCompiling}
                onClick={() => onChangeStrategy("lookahead")}
                className={`px-2.5 py-1.5 font-mono text-xs whitespace-nowrap cursor-pointer ${
                  strategy === "lookahead"
                    ? "bg-[#181b20] text-[#e6e8ec] border-b border-b-[#e6e8ec]"
                    : "bg-[#111317] text-[#7d8590]"
                }`}
              >
                Lookahead
              </button>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setDrawerOpen((prev) => !prev)}
            className="w-full rounded-[2px] border border-[#23262c] bg-[#111317] px-3 py-1.5 font-mono text-xs text-[#e6e8ec] hover:bg-[#181b20] cursor-pointer"
          >
            Edit OpenQASM {drawerOpen ? "[-]" : "[+]"}
          </button>

          <a
            href="https://www.saaryan.com"
            target="_blank"
            rel="noopener noreferrer"
            className="block text-center font-mono text-[11px] text-[#7d8590] hover:text-[#e6e8ec] pt-1 whitespace-nowrap"
          >
            &larr; saaryan.com
          </a>
        </div>
      )}

      {/* Collapsible OpenQASM Drawer */}
      {drawerOpen && (
        <div className="border-t border-[#23262c] px-4 py-3 bg-[#0b0c0e]">
          <div className="flex flex-col gap-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-mono uppercase tracking-wider text-[#7d8590]">
                OPENQASM 2.0 SOURCE / MAX 16 QUBITS
              </span>
              <button
                type="button"
                disabled={isCompiling}
                onClick={onCompileQasm}
                className="rounded-[2px] border border-[#343944] bg-[#111317] px-3.5 py-1 font-mono text-xs font-medium text-[#e6e8ec] hover:bg-[#181b20] transition-colors cursor-pointer disabled:opacity-50"
              >
                {isCompiling ? "Compiling..." : "Compile"}
              </button>
            </div>
            <textarea
              value={qasm}
              onChange={(e) => onChangeQasm(e.target.value)}
              spellCheck={false}
              rows={7}
              placeholder={'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[4];\nh q[0];\ncx q[0],q[1];'}
              className="w-full rounded-[2px] border border-[#23262c] bg-[#111317] p-3 font-mono text-xs leading-relaxed text-[#e6e8ec] placeholder:text-[#525866] focus:border-[#7d8590] focus:outline-none resize-y"
            />
          </div>
        </div>
      )}

      {/* Error Banner */}
      {error && (
        <div
          role="alert"
          className="border-t border-[#5c2328] bg-[#191012] px-4 py-2 font-mono text-xs text-[#f87171]"
        >
          <span className="break-words">COMPILATION ERROR: {error}</span>
        </div>
      )}
    </header>
  );
}
