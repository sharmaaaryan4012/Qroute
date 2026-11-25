# QRoute

A cross-modality quantum circuit compiler, lookahead qubit router, and noise-aware simulator comparing Superconducting, Trapped-Ion, and Neutral-Atom architectures.

[Live Demo](https://qroute.saaryan.com) · [Architecture](#architecture) · [Evaluation](#evaluation)

## Overview

Quantum processors across physical modalities exhibit fundamentally opposing architectural trade-offs: superconducting transmons execute nanosecond-scale microwave pulses over sparse nearest-neighbor coupling lattices; trapped-ion chains offer all-to-all connectivity and seconds-scale coherence at millisecond-range two-qubit gate latencies; and neutral-atom optical-tweezer arrays occupy a middle regime with Rydberg blockade radius connectivity and native `CZ` gates. Standard black-box compilers obscure these hardware-level trade-offs and make it difficult to compare routing overhead, native gate expansion, and decoherence side by side. QRoute solves this by implementing an inspectable, end-to-end compiler pipeline from scratch—without calling `qiskit.transpile()` or Qiskit transpiler passes—paired with a precision EDA workbench that visualizes per-edge SWAP congestion, native OpenQASM 2.0 output, and Estimated Success Probability (ESP) across modalities in real time.

## Key Results

- **59%–78% SWAP Reduction via Bidirectional SABRE Lookahead:** Across `qft_5`, `ghz_10`, `qaoa_6`, and `grover_4` on the 16-qubit sparse Superconducting brickwork topology (`sc_16`), SABRE lookahead routing reduced inserted SWAPs from `15 → 6` (`qft_5`), `11 → 4` (`ghz_10`), `17 → 7` (`qaoa_6`), and `49 → 11` (`grover_4`) compared to Greedy shortest-path routing.
- **100% Logical Unitary Equivalence & Zero `qiskit.transpile()` Usage:** Verified across all 49 `pytest` checks using `qiskit.quantum_info.Operator` (accounting for initial/final logical-to-physical permutations and ancilla SWAPs), with AST enforcement confirming zero transpiler imports or calls in `backend/app/`.
- **Cross-Modality Speed vs. Fidelity Trade-offs Quantified:** On `qft_5`, Superconducting (`sc_16`) executes in `10.34 µs` at `51.8%` ESP (6 SWAPs), Neutral-Atom (`na_16`) completes in `36.0 µs` at `80.3%` ESP (1 SWAP), and Trapped-Ion (`ion_16`) achieves `89.0%` ESP (0 SWAPs) at `3,390 µs` runtime.

## Key Features

- **From-Scratch Compiler Pipeline:** Custom `QuantumCircuitIR` and NetworkX dependency DAG, multi-qubit gate unrolling (`ccx`, `cswap`), Greedy and bidirectional SABRE lookahead routing, exact NumPy $SU(2)$ ZYZ Euler synthesis, and native-preserving peephole optimization.
- **Cross-Modality 16-Qubit Hardware Models:** Compares **Superconducting (16q)** (`sc_16`, 4×4 sparse brickwork, native `CX` + `RZ/SX/X` with zero-duration virtual-Z), **Trapped-Ion (16q)** (`ion_16`, $K_{16}$ all-to-all, native `RZZ` + `RX/RY/RZ`), and **Neutral-Atom (16q)** (`na_16`, 4×4 Rydberg blockade array, native `CZ` + `RX/RY/RZ`).
- **Parallel DAG Noise & Runtime Simulator:** ASAP parallel DAG scheduler computing critical-path execution time, per-qubit idle windows, $T_1/T_2$ relaxation/dephasing fidelity, gate error fidelity, and readout ESP.
- **Swiss-Grid EDA Workbench:** Two-row precision interface featuring preset circuits (`5q QFT`, `10q GHZ`, `6q QAOA`, `4q Grover`), an inline OpenQASM 2.0 editor, flat thermal SVG SWAP edge heatmaps with link tooltips, native OpenQASM inspection modals, and a live cross-modality metrics comparison table.

## Architecture

QRoute is structured into three tiers: an OpenQASM 2.0 ingestion and DAG intermediate representation layer, a modular from-scratch compiler and parallel noise-estimation engine, and a Next.js EDA comparison workbench.

```mermaid
flowchart TB
    subgraph InputPlane["1. Ingestion & Hardware Modeling"]
        QASM["OpenQASM 2.0 Source / Presets<br/>(qiskit.qasm2.loads & dumps)"]
        IR["QuantumCircuitIR & NetworkX DAG<br/>(Topological Dependencies & Stats)"]
        HW["Hardware Profiles<br/>• sc_16 (Brickwork · CX)<br/>• ion_16 (All-to-All · RZZ)<br/>• na_16 (Rydberg · CZ)"]
        QASM --> IR
    end

    subgraph CompilerPlane["2. From-Scratch Compiler & Noise Engine"]
        Unroll["Multi-Qubit Unroller<br/>(ccx / cswap → 1Q + CX)"]
        Router["Qubit Router<br/>• Greedy Shortest-Path<br/>• Bidirectional SABRE Lookahead + Decay"]
        Decomp["Native Gate Decomposer<br/>(2Q Basis Translation + SU(2) ZYZ Euler)"]
        Opt["Peephole Optimizer<br/>(1Q Fusion · 2Q Cancellation · Commutation)"]
        Noise["Parallel DAG ASAP Scheduler<br/>(Critical Path · Idle T1/T2 · Gate/Readout ESP)"]

        IR --> Unroll
        HW --> Router
        Unroll --> Router
        Router --> Decomp
        Decomp --> Opt
        Opt --> Noise
    end

    subgraph WorkbenchPlane["3. Precision EDA Workbench (Next.js 16)"]
        API["FastAPI Service<br/>(/compare · /compile · /hardware · /benchmarks)"]
        Controls["Two-Row Control Bar<br/>(Presets · Greedy/Lookahead · OpenQASM Editor)"]
        SVG["3-Column Topology Grid<br/>(Thermal SWAP Edges · Hover Link Tooltips · Native QASM)"]
        Table["Metrics Comparison Table<br/>(Depth · 1Q/2Q Counts · SWAP Delta · Runtime µs · ESP %)"]

        Noise --> API
        API --> Controls
        API --> SVG
        API --> Table
    end
```

### Design Decisions

| Decision | Rationale | Trade-off |
| :--- | :--- | :--- |
| **Zero `qiskit.transpile()` Compiler Passes** | Ensures every IR, routing, decomposition, optimization, and scheduling algorithm is explicit, inspectable, and hardware-agnostic; Qiskit is restricted strictly to `qasm2` I/O, benchmarks, and `Operator` equivalence verification. | Gives up Qiskit's built-in C++/Rust pass speed for ultra-deep circuits (>10k gates) in exchange for transparent Python/NetworkX/NumPy pass implementations. |
| **Bidirectional SABRE (`F → B → F`) + Escape Fallback** | Running forward-backward-forward passes optimizes initial logical-to-physical placement for sparse topologies while lookahead + decay mitigates local SWAP congestion; a shortest-path stagnation escape guarantees finite termination. | Multi-pass search adds ~2–3× routing compute overhead compared to single-pass Greedy routing (still <5 ms on 16-qubit benchmarks). |
| **Exact NumPy $SU(2)$ ZYZ Synthesis & Native Peephole** | Fuses arbitrary consecutive 1Q chains into minimal native rotations (`rx/ry/rz` or `rz/sx/x`) and pushes commuting `rz`/`rx` gates past `cx`/`cz`/`rzz`/`rxx` to eliminate redundant rotations. | Optimizes within 1Q/2Q peephole windows rather than performing full KAK Weyl-chamber 2Q block re-synthesis. |
| **Parallel ASAP DAG Noise Model** | Captures realistic hardware trade-offs—zero-duration virtual-Z on superconducting vs. slow MS/RZZ gates and long $T_1/T_2$ coherence on trapped ions—directly from scheduled critical paths and per-qubit idle gaps. | Uses an analytical product-fidelity ESP model rather than full density-matrix Kraus channel simulation, keeping interactive comparison latency under ~15 ms. |

## Tech Stack

- **Languages:** Python 3.11+, TypeScript 5
- **Frameworks:** FastAPI 0.165, Pydantic 2.14, Next.js 16.4 (App Router), React 19.3
- **Scientific & Graph Libraries:** NetworkX 3.6, NumPy 2.4, Qiskit 2.6 (`qasm2` I/O & `Operator` test verification only)
- **Infrastructure:** Uvicorn 0.54, Tailwind CSS 4.3, Pytest 9.2, HTTPX 0.28

## How It Works

1. **OpenQASM 2.0 Ingestion:** `parser.py` parses input OpenQASM 2.0 via `qiskit.qasm2.loads`, recursively unrolls any custom gate definitions, and builds a `QuantumCircuitIR` dependency DAG using `networkx.DiGraph`.
2. **Pre-Routing Unrolling:** `decomposer.py` unrolls $\ge 3$-qubit operations (`ccx`, `cswap`) into 1Q and `cx` primitives so every multi-qubit gate can be routed onto 2-qubit coupling edges.
3. **Topology-Aware Routing:** `router.py` maps logical qubits onto physical qubits using either a **Greedy** shortest-path heuristic or a **SABRE-style bidirectional Lookahead + Decay** heuristic (`forward -> backward -> forward` layout refinement), recording every gate and inserted `swap` in `routing_trace`.
4. **Native Decomposition & Peephole Optimization:** `decomposer.py` translates all routed 2Q gates into the hardware's native 2Q gate (`cx`, `cz`, `rzz`, or `rxx`) and synthesizes fused 1Q unitaries via exact NumPy $SU(2)$ ZYZ Euler angles. `optimizer.py` then iteratively cancels adjacent inverse 2Q pairs, merges `rxx`/`rzz` rotations, commutes `rz`/`rx` gates past `cz`/`cx`/`rzz`/`rxx`, and re-folds 1Q chains.
5. **Parallel DAG Scheduling & ESP Estimation:** `noise_model.py` runs an ASAP topological schedule over the compiled DAG to compute `total_duration_ns`, per-qubit idle times, $T_1/T_2$ decoherence decay, gate errors (treating superconducting `rz` as virtual-Z), and readout fidelity.

## Getting Started

### Prerequisites

- **Python:** `>= 3.11`
- **Node.js:** `>= 18.18.0` (LTS recommended)

### Installation

Clone the repository and install backend and frontend dependencies:

```bash
git clone https://github.com/sharmaaaryan4012/Qroute.git
cd Qroute

# Backend virtual environment
cd backend
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Frontend dependencies
cd ../frontend
npm install
```

### Configuration

- **Backend (`CORS_ORIGINS`):** Optional comma-separated allowed origins environment variable. Defaults to:
  `http://localhost:3000,https://qroute.saaryan.com,https://www.qroute.saaryan.com`
- **Frontend (`NEXT_PUBLIC_API_URL`):** Optional API base URL in `frontend/.env.local` (defaults to `http://localhost:8000`):

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### Run

Start the FastAPI backend (`http://127.0.0.1:8000`):

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Start the Next.js development server (`http://localhost:3000`):

```bash
cd frontend
npm run dev
```

To run the backend verification suite (`49` tests):

```bash
cd backend
.venv/bin/python -m pytest -v
```

To run TypeScript checks and build the frontend for production:

```bash
cd frontend
npx tsc --noEmit && npm run build
```

## Evaluation

- **Benchmarks:** Four primary 16-qubit comparison benchmarks (`qft_5`, `ghz_10`, `qaoa_6`, `grover_4`) plus `bell_2`, `ghz_5`, `ghz_9`, `grover_3`, `adder_4`, `qft_4`, `qft_6`, and `vqe_6`.
- **Baselines:** Single-pass Greedy shortest-path routing (`greedy`) compared against bidirectional SABRE lookahead routing (`lookahead`) across `sc_16`, `ion_16`, and `na_16`.
- **Metrics:** Inserted SWAP count (`inserted_swaps`), compiled DAG depth (`depth`), native 1Q/2Q gate counts, ASAP parallel runtime (`µs`), Estimated Success Probability (`ESP %`), and exact logical unitary equivalence (`qiskit.quantum_info.Operator.equiv`).
- **Results (Lookahead / SABRE across 16-Qubit Modalities):**

| Benchmark | `sc_16` SWAPs (vs Greedy) | `sc_16` Runtime / ESP | `ion_16` SWAPs | `ion_16` Runtime / ESP | `na_16` SWAPs (vs Greedy) | `na_16` Runtime / ESP |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`qft_5`** | `6` (`-60%` vs `15`) | `10.34 µs` / `51.8%` | `0` | `3,390 µs` / **`89.0%`** | `1` (`-86%` vs `7`) | `36.0 µs` / `80.3%` |
| **`ghz_10`** | `4` (`-64%` vs `11`) | `6.37 µs` / `44.2%` | `0` | `1,660 µs` / **`91.7%`** | `1` (`-50%` vs `2`) | `11.6 µs` / `84.1%` |
| **`qaoa_6`** | `7` (`-59%` vs `17`) | `12.05 µs` / `40.9%` | `0` | `1,480 µs` / **`91.9%`** | `3` (`-50%` vs `6`) | `57.2 µs` / `73.2%` |
| **`grover_4`** | `11` (`-78%` vs `49`) | `27.05 µs` / `28.1%` | `0` | `11,190 µs` / **`79.5%`** | `0` (`0` vs `0`) | `95.4 µs` / `70.2%` |

## Project Structure

```text
Qroute/
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI service, CORS config, compilation pipeline
│   │   ├── models.py             # Pydantic v2 schemas for hardware, circuits, & metrics
│   │   ├── hardware_profiles.py  # Superconducting, Trapped-Ion, & Neutral-Atom specs
│   │   ├── ir.py                 # QuantumCircuitIR & NetworkX dependency DAG
│   │   ├── parser.py             # OpenQASM 2.0 I/O via qiskit.qasm2.loads/dumps
│   │   ├── router.py             # Greedy & bidirectional SABRE lookahead qubit router
│   │   ├── decomposer.py         # 3Q unrolling, 2Q basis translation, SU(2) ZYZ Euler
│   │   ├── optimizer.py          # Native-preserving peephole optimization passes
│   │   ├── noise_model.py        # Parallel ASAP DAG scheduler & T1/T2 ESP estimator
│   │   └── benchmarks.py         # Preset OpenQASM 2.0 benchmark circuits
│   ├── tests/
│   │   ├── test_router.py        # Topology validity & unitary equivalence routing tests
│   │   ├── test_decomposer.py    # Euler synthesis, 2Q/3Q unrolling, & optimizer tests
│   │   └── test_pipeline.py      # End-to-end API, cross-modality, & AST no-transpile tests
│   └── requirements.txt          # Pinned Python dependencies
├── frontend/
│   ├── src/
│   │   ├── app/                  # Next.js 16 App Router page, layout, icon, & 404
│   │   ├── components/           # CircuitControls, TopologyGraph (SVG), & MetricsTable
│   │   └── lib/                  # Typed FastAPI client & domain interfaces
│   ├── next.config.ts
│   ├── package.json
│   └── tsconfig.json
├── .gitignore
└── README.md
```

## Limitations and Future Work

- **Current limitations:** Routing models logical SWAPs on static hardware coupling graphs rather than synthesizing physical optical-tweezer shuttling trajectories (`neutral_atom`) or segmented QCCD ion-transport schedules (`ion_qccd_16`). Noise estimation uses an analytical product-fidelity ESP formula rather than density-matrix simulation.
- **Known failure cases:** OpenQASM 2.0 circuits exceeding 16 logical qubits are rejected against the 16-qubit comparison profiles (`sc_16`, `ion_16`, `na_16`); non-standard custom OpenQASM gates without inline gate definitions cannot be decomposed.
- **Planned improvements:** Physical atom-reconfiguration and QCCD shuttling pass with distance-weighted transport latency, Cartan/KAK Weyl-chamber 2-qubit unitary re-synthesis, and pulse-level schedule export.

## Status and Contributions

QRoute is an active engineering project and interactive compiler demonstration hosted at [qroute.saaryan.com](https://qroute.saaryan.com). Bug reports, benchmark additions, and pull requests are welcome via GitHub issues.

## License

Copyright © 2026 Aaryan Sharma. All Rights Reserved.
