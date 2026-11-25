"use client";

import { useState } from "react";
import type { CompareEntry, HardwareProfile } from "@/lib/types";

interface TopologyCardProps {
  profile: HardwareProfile;
  result?: CompareEntry;
  isLoading?: boolean;
}

interface HoveredEdge {
  qA: number;
  qB: number;
  swaps: number;
  x: number;
  y: number;
}

const SVG_WIDTH = 340;
const SVG_HEIGHT = 236;
const PAD_X = 36;
const PAD_Y = 30;

function getSwapEdgeColor(swaps: number, maxSwaps: number): string {
  if (swaps <= 0 || maxSwaps <= 0) return "#23262c";
  const ratio = swaps / maxSwaps;
  if (ratio >= 0.67) return "#dc2626"; // vermilion
  if (ratio >= 0.34) return "#ea580c"; // burnt orange
  return "#d97706"; // amber
}

function getSwapStrokeWidth(swaps: number, maxSwaps: number, isAllToAll: boolean): number {
  if (swaps <= 0) return isAllToAll ? 0.75 : 1.15;
  const ratio = maxSwaps > 0 ? swaps / maxSwaps : 1;
  return 2.2 + ratio * 1.8;
}

function getEdgeSwapCount(
  edgeSwaps: Record<string, number>,
  u: number,
  v: number
): number {
  const a = Math.min(u, v);
  const b = Math.max(u, v);
  return edgeSwaps[`${a}-${b}`] ?? edgeSwaps[`${b}-${a}`] ?? 0;
}

function normalizePositions(
  positions: Record<string, [number, number]>
): Record<number, { x: number; y: number }> {
  const entries = Object.entries(positions);
  if (entries.length === 0) return {};

  const xs = entries.map(([, p]) => p[0]);
  const ys = entries.map(([, p]) => p[1]);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);

  const spanX = Math.max(1e-6, maxX - minX);
  const spanY = Math.max(1e-6, maxY - minY);
  const usableW = SVG_WIDTH - 2 * PAD_X;
  const usableH = SVG_HEIGHT - 2 * PAD_Y;

  const mapped: Record<number, { x: number; y: number }> = {};
  for (const [key, [rawX, rawY]] of entries) {
    const q = Number(key);
    mapped[q] = {
      x: PAD_X + ((rawX - minX) / spanX) * usableW,
      y: PAD_Y + ((rawY - minY) / spanY) * usableH,
    };
  }
  return mapped;
}

export function TopologySkeleton({ title }: { title: string }) {
  return (
    <div className="flex flex-col bg-[#111317] min-w-0">
      <div className="flex items-center justify-between gap-2 border-b border-[#23262c] px-4 py-2.5">
        <span className="text-xs font-semibold text-[#e6e8ec]">{title}</span>
        <div className="h-3 w-28 bg-[#1a1d24] animate-pulse" />
      </div>
      <div className="h-56 bg-[#0b0c0e] p-4 flex flex-col justify-between">
        <div className="grid grid-cols-4 gap-4 my-auto px-6">
          {Array.from({ length: 16 }).map((_, idx) => (
            <div key={idx} className="mx-auto h-4 w-4 bg-[#1a1d24] animate-pulse" />
          ))}
        </div>
      </div>
      <div className="flex items-center justify-between border-t border-[#23262c] px-4 py-2">
        <div className="h-3 w-32 bg-[#1a1d24] animate-pulse" />
        <div className="h-6 w-28 bg-[#1a1d24] animate-pulse" />
      </div>
    </div>
  );
}

export function TopologyCard({ profile, result, isLoading }: TopologyCardProps) {
  const [hoveredEdge, setHoveredEdge] = useState<HoveredEdge | null>(null);
  const [showQasmModal, setShowQasmModal] = useState(false);
  const [copied, setCopied] = useState(false);

  const coords = normalizePositions(profile.positions);
  const activeSet = new Set(result?.active_qubits ?? []);
  const edgeSwaps = result?.edge_swap_counts ?? {};
  const maxSwaps = Math.max(0, ...Object.values(edgeSwaps));

  const native2q = (
    result?.native_2q_gates?.[0] ||
    profile.native_2q_gates[0] ||
    "cx"
  ).toUpperCase();
  const swapCount = result?.swap_count ?? 0;

  const handleCopy = async () => {
    if (!result?.compiled_qasm) return;
    try {
      await navigator.clipboard.writeText(result.compiled_qasm);
    } catch {
      const textarea = document.createElement("textarea");
      textarea.value = result.compiled_qasm;
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <>
      <div className="flex flex-col bg-[#111317] min-w-0">
        {/* Card Header: Crisp typographic metadata, zero pill badges */}
        <div className="flex items-center justify-between gap-2 border-b border-[#23262c] px-4 py-2.5">
          <h2 className="text-xs font-semibold tracking-tight text-[#e6e8ec] truncate">
            {profile.name}
          </h2>
          <div className="shrink-0 font-mono text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590]">
            <span>2Q: {native2q}</span>
            <span className="mx-1.5 text-[#343944]">/</span>
            <span className={swapCount > 0 ? "text-[#e6e8ec]" : "text-[#7d8590]"}>
              SWAPS: {result ? swapCount : "--"}
            </span>
          </div>
        </div>

        {/* SVG Coupling Graph Canvas */}
        <div className="relative flex-1 bg-[#0b0c0e] p-2 overflow-hidden">
          {isLoading && !result ? (
            <div className="h-56 p-4 flex items-center justify-center">
              <div className="grid grid-cols-4 gap-5 w-48">
                {Array.from({ length: 16 }).map((_, idx) => (
                  <div key={idx} className="mx-auto h-3.5 w-3.5 bg-[#1a1d24] animate-pulse" />
                ))}
              </div>
            </div>
          ) : (
            <svg
              viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
              className="w-full h-56 select-none"
              role="img"
              aria-label={`${profile.name} coupling topology`}
            >
              {/* Draw unused edges first, then thermal SWAP edges on top (zero blur/glow) */}
              {profile.edges
                .slice()
                .sort(
                  ([a1, b1], [a2, b2]) =>
                    getEdgeSwapCount(edgeSwaps, a1, b1) -
                    getEdgeSwapCount(edgeSwaps, a2, b2)
                )
                .map(([u, v]) => {
                  const p1 = coords[u];
                  const p2 = coords[v];
                  if (!p1 || !p2) return null;

                  const a = Math.min(u, v);
                  const b = Math.max(u, v);
                  const key = `${a}-${b}`;
                  const swaps = getEdgeSwapCount(edgeSwaps, u, v);
                  const stroke = getSwapEdgeColor(swaps, maxSwaps);
                  const strokeWidth = getSwapStrokeWidth(
                    swaps,
                    maxSwaps,
                    profile.all_to_all
                  );
                  const midX = (p1.x + p2.x) / 2;
                  const midY = (p1.y + p2.y) / 2;

                  return (
                    <g key={key}>
                      <line
                        x1={p1.x}
                        y1={p1.y}
                        x2={p2.x}
                        y2={p2.y}
                        stroke={stroke}
                        strokeWidth={strokeWidth}
                        strokeLinecap="butt"
                        strokeOpacity={
                          swaps > 0 ? 1 : profile.all_to_all ? 0.55 : 0.95
                        }
                      />
                      {/* Wide transparent hit target for edge tooltip */}
                      <line
                        x1={p1.x}
                        y1={p1.y}
                        x2={p2.x}
                        y2={p2.y}
                        stroke="transparent"
                        strokeWidth={12}
                        className="cursor-pointer"
                        onMouseEnter={() =>
                          setHoveredEdge({ qA: a, qB: b, swaps, x: midX, y: midY })
                        }
                        onMouseLeave={() => setHoveredEdge(null)}
                      />
                    </g>
                  );
                })}

              {/* Physical Qubit Nodes */}
              {Object.entries(coords).map(([qStr, pos]) => {
                const q = Number(qStr);
                const isActive = activeSet.has(q);
                return (
                  <g key={q} transform={`translate(${pos.x}, ${pos.y})`}>
                    {isActive && (
                      <circle
                        r={12}
                        fill="none"
                        stroke="#7d8590"
                        strokeWidth={1}
                        strokeOpacity={0.65}
                      />
                    )}
                    <circle
                      r={9}
                      fill={isActive ? "#e6e8ec" : "#1a1d24"}
                      stroke={isActive ? "#e6e8ec" : "#2a2f3a"}
                      strokeWidth={1}
                    />
                    <text
                      textAnchor="middle"
                      dominantBaseline="central"
                      style={{ fontVariantNumeric: "tabular-nums" }}
                      className={`font-mono text-[9px] font-semibold pointer-events-none ${
                        isActive ? "fill-[#0b0c0e]" : "fill-[#525866]"
                      }`}
                    >
                      {q}
                    </text>
                  </g>
                );
              })}
            </svg>
          )}

          {/* Edge Hover Tooltip */}
          {hoveredEdge && (
            <div
              className="pointer-events-none absolute z-20 -translate-x-1/2 -translate-y-full rounded-[2px] border border-[#343944] bg-[#111317] px-2 py-1 font-mono text-[11px] tabular-nums text-[#e6e8ec] whitespace-nowrap"
              style={{
                left: `${Math.min(78, Math.max(22, (hoveredEdge.x / SVG_WIDTH) * 100))}%`,
                top: `${Math.max(16, (hoveredEdge.y / SVG_HEIGHT) * 100)}%`,
              }}
            >
              Link (q{hoveredEdge.qA} ↔ q{hoveredEdge.qB}):{" "}
              <span
                className={
                  hoveredEdge.swaps > 0
                    ? "text-[#d97706] font-semibold"
                    : "text-[#7d8590]"
                }
              >
                {hoveredEdge.swaps} {hoveredEdge.swaps === 1 ? "SWAP" : "SWAPs"}
              </span>
            </div>
          )}
        </div>

        {/* Card Footer */}
        <div className="flex items-center justify-between gap-2 border-t border-[#23262c] px-4 py-2 bg-[#111317]">
          <div className="flex items-center gap-3 font-mono text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590]">
            <span>
              ACTIVE{" "}
              <span className="text-[#e6e8ec]">
                {result ? `${activeSet.size}/${profile.num_qubits}` : `--/${profile.num_qubits}`}
              </span>
            </span>
            <span>
              ESP{" "}
              <span className="text-[#e6e8ec]">
                {result
                  ? `${(result.noise_estimate.estimated_fidelity * 100).toFixed(1)}%`
                  : "--"}
              </span>
            </span>
          </div>

          <button
            type="button"
            disabled={!result?.compiled_qasm}
            onClick={() => setShowQasmModal(true)}
            className="rounded-[2px] border border-[#23262c] bg-[#0b0c0e] px-2.5 py-1 font-mono text-[11px] text-[#e6e8ec] hover:bg-[#181b20] hover:border-[#343944] transition-colors cursor-pointer disabled:opacity-40"
          >
            View Native QASM
          </button>
        </div>
      </div>

      {/* Native QASM Modal */}
      {showQasmModal && result && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`${profile.name} / Native OpenQASM 2.0`}
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#0b0c0e]/85 p-4"
          onClick={() => setShowQasmModal(false)}
        >
          <div
            className="w-full max-w-2xl border border-[#23262c] bg-[#111317] overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#23262c] px-4 py-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <h3 className="text-sm font-semibold text-[#e6e8ec] truncate">
                  {profile.name} / Native OpenQASM 2.0
                </h3>
                <span className="shrink-0 font-mono text-[11px] uppercase tracking-wider text-[#7d8590]">
                  2Q: {native2q}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleCopy}
                  className="rounded-[2px] border border-[#23262c] bg-[#0b0c0e] px-2.5 py-1 font-mono text-xs text-[#e6e8ec] hover:bg-[#181b20] hover:border-[#343944] cursor-pointer"
                >
                  {copied ? "Copied!" : "Copy QASM"}
                </button>
                <button
                  type="button"
                  onClick={() => setShowQasmModal(false)}
                  className="rounded-[2px] border border-[#23262c] bg-[#0b0c0e] px-2.5 py-1 font-mono text-xs text-[#7d8590] hover:text-[#e6e8ec] hover:bg-[#181b20] cursor-pointer"
                >
                  Close
                </button>
              </div>
            </div>

            <div className="p-4">
              <div className="mb-2.5 flex flex-wrap items-center gap-4 font-mono text-[11px] uppercase tracking-wider tabular-nums text-[#7d8590]">
                <span>DEPTH: {result.compiled_stats.depth}</span>
                <span>1Q: {result.compiled_stats.single_qubit_gates}</span>
                <span>2Q: {result.compiled_stats.two_qubit_gates}</span>
                <span>SWAPS: {result.swap_count}</span>
              </div>
              <pre className="max-h-96 overflow-auto border border-[#23262c] bg-[#0b0c0e] p-3 font-mono text-xs leading-relaxed text-[#e6e8ec] tabular-nums">
                {result.compiled_qasm}
              </pre>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
