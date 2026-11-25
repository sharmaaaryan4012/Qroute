"""Preset quantum benchmark circuits exported via qiskit.qasm2.dumps (no transpile)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from qiskit import QuantumCircuit
from qiskit.circuit.library import QFTGate
from qiskit.qasm2 import dumps

from app.models import BenchmarkCircuitResponse, BenchmarkInfo
from app.parser import qasm_to_ir


@dataclass(frozen=True)
class _BenchmarkSpec:
    id: str
    name: str
    description: str
    num_qubits: int
    category: str
    qasm: str


def _make_bell_2() -> str:
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    return dumps(qc)


def _make_ghz(n: int) -> str:
    qc = QuantumCircuit(n)
    qc.h(0)
    for i in range(n - 1):
        qc.cx(i, i + 1)
    return dumps(qc)


def _make_ghz_star(n: int) -> str:
    """Star-pattern GHZ fanout from qubit 0 to test routing congestion."""
    qc = QuantumCircuit(n)
    qc.h(0)
    for i in range(1, n):
        qc.cx(0, i)
    return dumps(qc)


def _make_qft(n: int) -> str:
    qc = QuantumCircuit(n)
    qc.append(QFTGate(n), range(n))
    return dumps(qc.decompose())


def _make_grover_3() -> str:
    """3-qubit Grover search marking |101>."""
    qc = QuantumCircuit(3)
    for q in range(3):
        qc.h(q)
    # Oracle for |101>: flip middle qubit, apply CCZ via H-CCX-H, flip back
    qc.x(1)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    qc.x(1)
    # Diffusion
    for q in range(3):
        qc.h(q)
        qc.x(q)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    for q in range(3):
        qc.x(q)
        qc.h(q)
    return dumps(qc)


def _make_adder_4() -> str:
    """4-qubit ripple-carry quantum half/full-adder building block."""
    qc = QuantumCircuit(4)
    # Prepare |a=1, b=1> on qubits 1, 2 with carry-in on 0, sum on 2, carry-out on 3
    qc.x(1)
    qc.x(2)
    # Majority / Carry + Sum
    qc.ccx(1, 2, 3)
    qc.cx(1, 2)
    qc.ccx(0, 2, 3)
    qc.cx(0, 2)
    return dumps(qc)


def _make_grover_4() -> str:
    """4-qubit Grover search marking |1011>."""
    qc = QuantumCircuit(4)
    for q in range(4):
        qc.h(q)
    # Two Grover iterations
    for _ in range(2):
        # Oracle for |1011>: flip q[1] (zero bit), apply CCCZ via H(3) + MCX([0,1,2], 3) + H(3)
        qc.x(1)
        qc.h(3)
        qc.mcx([0, 1, 2], 3)
        qc.h(3)
        qc.x(1)
        # Diffusion
        for q in range(4):
            qc.h(q)
            qc.x(q)
        qc.h(3)
        qc.mcx([0, 1, 2], 3)
        qc.h(3)
        for q in range(4):
            qc.x(q)
            qc.h(q)
    return dumps(qc.decompose())


def _make_qaoa_6() -> str:
    """6-qubit MaxCut QAOA circuit (p=2) on a 3-regular graph."""
    edges = [(0, 1), (0, 3), (0, 4), (1, 2), (1, 5), (2, 3), (2, 4), (3, 5), (4, 5)]
    gammas = [0.62, 1.15]
    betas = [0.41, 0.27]
    qc = QuantumCircuit(6)
    for q in range(6):
        qc.h(q)
    for gamma, beta in zip(gammas, betas):
        for u, v in edges:
            qc.rzz(2.0 * gamma, u, v)
        for q in range(6):
            qc.rx(2.0 * beta, q)
    return dumps(qc)


def _make_vqe_6() -> str:
    """6-qubit hardware-efficient + cross-coupled variational ansatz."""
    qc = QuantumCircuit(6)
    for layer in range(2):
        for q in range(6):
            qc.ry(0.35 * (layer + 1) + 0.1 * q, q)
            qc.rz(0.25 * (layer + 1) - 0.05 * q, q)
        for q in range(5):
            qc.cx(q, q + 1)
        qc.cx(5, 0)
        qc.cx(0, 3)
        qc.cx(1, 4)
        qc.cx(2, 5)
    for q in range(6):
        qc.ry(0.15 * math.pi, q)
    return dumps(qc)


def _build_benchmarks() -> dict[str, _BenchmarkSpec]:
    specs = [
        _BenchmarkSpec(
            id="qft_5",
            name="5q QFT",
            description="5-qubit Quantum Fourier Transform with all-to-all controlled phase rotations.",
            num_qubits=5,
            category="transform",
            qasm=_make_qft(5),
        ),
        _BenchmarkSpec(
            id="ghz_10",
            name="10q GHZ",
            description="10-qubit GHZ star-fanout entanglement benchmark.",
            num_qubits=10,
            category="entanglement",
            qasm=_make_ghz_star(10),
        ),
        _BenchmarkSpec(
            id="qaoa_6",
            name="6q QAOA",
            description="6-qubit 2-layer MaxCut QAOA circuit on a 3-regular interaction graph.",
            num_qubits=6,
            category="variational",
            qasm=_make_qaoa_6(),
        ),
        _BenchmarkSpec(
            id="grover_4",
            name="4q Grover",
            description="4-qubit 2-iteration Grover search oracle + diffusion.",
            num_qubits=4,
            category="search",
            qasm=_make_grover_4(),
        ),
        _BenchmarkSpec(
            id="bell_2",
            name="Bell State (2Q)",
            description="Maximally entangled 2-qubit EPR pair (H + CX).",
            num_qubits=2,
            category="entanglement",
            qasm=_make_bell_2(),
        ),
        _BenchmarkSpec(
            id="ghz_5",
            name="GHZ Star Fanout (5Q)",
            description="5-qubit GHZ state with star-topology fanout from qubit 0.",
            num_qubits=5,
            category="entanglement",
            qasm=_make_ghz_star(5),
        ),
        _BenchmarkSpec(
            id="ghz_9",
            name="GHZ Linear Chain (9Q)",
            description="9-qubit Greenberger-Horne-Zeilinger state across 9 qubits.",
            num_qubits=9,
            category="entanglement",
            qasm=_make_ghz(9),
        ),
        _BenchmarkSpec(
            id="grover_3",
            name="Grover Search (3Q)",
            description="Single-iteration 3-qubit Grover search marking |101> using Toffoli gates.",
            num_qubits=3,
            category="search",
            qasm=_make_grover_3(),
        ),
        _BenchmarkSpec(
            id="adder_4",
            name="Quantum Ripple Adder (4Q)",
            description="4-qubit Toffoli-based quantum adder circuit.",
            num_qubits=4,
            category="arithmetic",
            qasm=_make_adder_4(),
        ),
        _BenchmarkSpec(
            id="qft_4",
            name="Quantum Fourier Transform (4Q)",
            description="4-qubit QFT with controlled-phase rotations and bit-reversal SWAPs.",
            num_qubits=4,
            category="transform",
            qasm=_make_qft(4),
        ),
        _BenchmarkSpec(
            id="qft_6",
            name="Quantum Fourier Transform (6Q)",
            description="6-qubit QFT exhibiting dense all-to-all qubit coupling demands.",
            num_qubits=6,
            category="transform",
            qasm=_make_qft(6),
        ),
        _BenchmarkSpec(
            id="vqe_6",
            name="VQE Cross-Coupled Ansatz (6Q)",
            description="6-qubit variational ansatz with ring and long-range entangling layers.",
            num_qubits=6,
            category="variational",
            qasm=_make_vqe_6(),
        ),
    ]
    return {s.id: s for s in specs}


BENCHMARKS: dict[str, _BenchmarkSpec] = _build_benchmarks()


def list_benchmarks() -> list[BenchmarkInfo]:
    """Return metadata for all preset benchmarks."""
    return [
        BenchmarkInfo(
            id=b.id,
            name=b.name,
            description=b.description,
            num_qubits=b.num_qubits,
            category=b.category,
        )
        for b in BENCHMARKS.values()
    ]


def get_benchmark(benchmark_id: str) -> BenchmarkCircuitResponse:
    """Return a preset benchmark circuit with OpenQASM 2.0 source and stats."""
    if benchmark_id not in BENCHMARKS:
        available = ", ".join(sorted(BENCHMARKS))
        raise KeyError(f"Unknown benchmark_id '{benchmark_id}'. Available: {available}")
    spec = BENCHMARKS[benchmark_id]
    ir = qasm_to_ir(spec.qasm)
    return BenchmarkCircuitResponse(
        id=spec.id,
        name=spec.name,
        description=spec.description,
        num_qubits=spec.num_qubits,
        category=spec.category,
        qasm=spec.qasm,
        stats=ir.compute_stats(),
    )
