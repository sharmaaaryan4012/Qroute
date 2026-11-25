# QRoute

Cross-modality quantum circuit compiler and noise-aware simulator ([qroute.saaryan.com](https://qroute.saaryan.com)).

QRoute compiles OpenQASM 2.0 circuits from scratch — without calling `qiskit.transpile()` or Qiskit transpiler passes — across three 16-qubit hardware modalities (**Superconducting**, **Trapped-Ion**, and **Neutral-Atom**) and visualizes topology routing pressure, gate overhead, and Estimated Success Probability (ESP).

## Architecture

### Hardware Targets (`backend/app/hardware_profiles.py`)
| Target ID | Modality | Qubits | Topology | Native 1Q | Native 2Q |
| --- | --- | --- | --- | --- | --- |
| `sc_16` | Superconducting | 16 | 4×4 Sparse Brickwork | `rz`, `sx`, `x` | `cx` |
| `ion_16` | Trapped-Ion | 16 | All-to-All ($K_{16}$) | `rx`, `ry`, `rz` | `rzz` |
| `na_16` | Neutral-Atom | 16 | 4×4 Rydberg Blockade | `rx`, `ry`, `rz` | `cz` |

*(Additional profiles `sc_heavy_hex_27`, `sc_grid_16`, `sc_linear_5`, `ion_all_to_all_11`, `ion_qccd_16`, and `na_rydberg_25` are registered in the backend for multi-topology verification.)*

### Compiler Passes (`backend/app/`)
- **`ir.py` & `parser.py`**: Custom `QuantumCircuitIR` and `GateNode` representation with NetworkX dependency DAG construction. Uses `qiskit.qasm2.loads` / `qiskit.qasm2.dumps` strictly for OpenQASM 2.0 I/O.
- **`router.py`**: From-scratch **Greedy** shortest-path router and **SABRE-style bidirectional Lookahead + Decay** router (`forward -> backward -> forward` initial layout search, extended lookahead set, and stagnation escape).
- **`decomposer.py`**: Unrolls multi-qubit gates (`ccx`, `cswap`), translates 2Q gates into native `cx`, `cz`, `rzz`, or `rxx` bases, and fuses/synthesizes 1Q gates via exact NumPy $SU(2)$ ZYZ Euler decomposition.
- **`optimizer.py`**: Iterative native-preserving peephole passes (1Q matrix folding + re-synthesis, adjacent self-inverse 2Q cancellation, `rxx`/`rzz` angle merging, and commutation-aware rotation push-through).
- **`noise_model.py`**: Parallel DAG ASAP scheduler computing critical-path runtime, per-qubit idle intervals, $T_1/T_2$ decoherence fidelity, gate error fidelity (treating superconducting `rz` as virtual-Z), and readout fidelity.

### Verification Suite (`backend/tests/`)
A 49-test `pytest` suite (`test_router.py`, `test_decomposer.py`, `test_pipeline.py`) enforces the no-`transpile` rule via AST inspection and verifies exact logical unitary equivalence against `qiskit.quantum_info.Operator` across all modalities and benchmarks.

## Local Quick Start

### 1. Backend (FastAPI)
```bash
cd backend
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Run tests
.venv/bin/python -m pytest -v

# Start API server (http://127.0.0.1:8000)
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Configure `CORS_ORIGINS` (comma-separated) to override the default allowed origins (`http://localhost:3000`, `https://qroute.saaryan.com`, `https://www.qroute.saaryan.com`).

### 2. Frontend (Next.js 16)
```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000**. Set `NEXT_PUBLIC_API_URL` if the backend runs on a non-local origin.
