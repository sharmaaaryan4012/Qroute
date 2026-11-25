"""Tests for Greedy and SABRE lookahead routing and logical unitary equivalence."""

from __future__ import annotations

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.circuit.library import QFTGate
from qiskit.qasm2 import dumps, loads
from qiskit.quantum_info import Operator, Statevector

from app.decomposer import decompose_circuit
from app.hardware_profiles import build_coupling_graph, get_hardware_profile
from app.parser import ir_to_qasm, qasm_to_ir
from app.router import route_circuit


def verify_logical_equivalence(
    qc_logical: QuantumCircuit,
    qc_physical: QuantumCircuit,
    initial_mapping: dict[int, int],
    final_mapping: dict[int, int],
) -> None:
    """Verify exact logical unitary equivalence up to global phase, accounting for
    initial/final qubit mappings and any ancilla physical qubits used during routing."""
    n_log = qc_logical.num_qubits

    # Restrict qc_physical to active physical qubits to keep statevector simulation compact
    active_phys = sorted(
        set(initial_mapping.values())
        | set(final_mapping.values())
        | {qc_physical.find_bit(q).index for inst in qc_physical.data for q in inst.qubits}
    )
    phys_to_compact = {p: idx for idx, p in enumerate(active_phys)}
    m_active = len(active_phys)

    qc_compact = QuantumCircuit(m_active)
    for inst in qc_physical.data:
        qargs = [phys_to_compact[qc_physical.find_bit(q).index] for q in inst.qubits]
        qc_compact.append(inst.operation, qargs)

    u_phys = Operator(qc_compact).data  # shape (2^m_active, 2^m_active)
    u_log_expected = Operator(qc_logical).data  # shape (2^n_log, 2^n_log)

    init_compact = [phys_to_compact[initial_mapping[lq]] for lq in range(n_log)]
    final_compact = [phys_to_compact[final_mapping[lq]] for lq in range(n_log)]

    # Build effective 2^n_log x 2^n_log matrix by initializing unused ancillas to |0>
    # and reading out logical qubits at final_compact (confirming ancillas return to |0>).
    u_extracted = np.zeros((2**n_log, 2**n_log), dtype=np.complex128)
    for x in range(2**n_log):
        in_idx = 0
        for lq in range(n_log):
            if (x >> lq) & 1:
                in_idx |= 1 << init_compact[lq]
        out_vec = u_phys[:, in_idx]

        # Extract amplitudes where all non-final ancilla bits are 0
        for y in range(2**n_log):
            out_idx = 0
            for lq in range(n_log):
                if (y >> lq) & 1:
                    out_idx |= 1 << final_compact[lq]
            u_extracted[y, x] = out_vec[out_idx]

    assert Operator(u_extracted).equiv(Operator(u_log_expected)), (
        "Routed physical circuit is not logically equivalent to input circuit!"
    )


def _assert_coupling_valid(routed_ir, profile) -> None:
    if profile.all_to_all:
        return
    graph = build_coupling_graph(profile)
    for op in routed_ir.ops:
        if op.is_unitary_gate and len(op.qubits) == 2:
            assert graph.has_edge(op.qubits[0], op.qubits[1]), (
                f"Gate {op.name} on non-adjacent qubits {op.qubits} for {profile.id}"
            )


@pytest.mark.parametrize("strategy", ["greedy", "sabre"])
@pytest.mark.parametrize("hw_id", ["sc_linear_5", "sc_grid_16", "sc_heavy_hex_27", "na_rydberg_25", "ion_all_to_all_11"])
def test_routing_preserves_topology_and_unitary_on_qft4(strategy: str, hw_id: str) -> None:
    profile = get_hardware_profile(hw_id)

    qc = QuantumCircuit(4)
    qc.append(QFTGate(4), range(4))
    qc = qc.decompose()

    ir = qasm_to_ir(dumps(qc))
    res = route_circuit(ir, profile, strategy=strategy, seed=42)

    _assert_coupling_valid(res.routed_ir, profile)
    if profile.all_to_all:
        assert res.swap_count == 0

    decomposed = decompose_circuit(res.routed_ir, profile)
    _assert_coupling_valid(decomposed, profile)
    qc_phys = loads(ir_to_qasm(decomposed))
    verify_logical_equivalence(qc, qc_phys, res.initial_mapping, res.final_mapping)


@pytest.mark.parametrize("strategy", ["greedy", "sabre"])
def test_routing_with_ancilla_swaps_and_non_contiguous_mapping(strategy: str) -> None:
    """Explicitly place 3 logical qubits on non-adjacent endpoints [0, 2, 4] of 5Q linear chain
    so SWAPs MUST pass through unused ancillas 1 and 3."""
    profile = get_hardware_profile("sc_linear_5")
    qc = QuantumCircuit(3)
    qc.h(0)
    qc.cx(0, 2)
    qc.cx(1, 2)
    qc.ccx(0, 1, 2)

    ir = qasm_to_ir(dumps(qc))
    res = route_circuit(
        ir,
        profile,
        strategy=strategy,
        initial_mapping={0: 0, 1: 4, 2: 2},
        seed=7,
    )
    _assert_coupling_valid(res.routed_ir, profile)
    assert res.swap_count >= 1

    decomposed = decompose_circuit(res.routed_ir, profile)
    qc_phys = loads(ir_to_qasm(decomposed))
    verify_logical_equivalence(qc, qc_phys, res.initial_mapping, res.final_mapping)


def test_sabre_outperforms_or_matches_greedy_on_dense_5q_circuit() -> None:
    profile = get_hardware_profile("sc_linear_5")
    qc = QuantumCircuit(5)
    for layer in range(3):
        for q in range(5):
            qc.ry(0.3 * (q + 1), q)
        qc.cx(0, 4)
        qc.cx(1, 3)
        qc.cx(0, 2)
        qc.cx(2, 4)
        qc.cx(1, 4)

    ir = qasm_to_ir(dumps(qc))
    greedy_res = route_circuit(ir, profile, strategy="greedy", seed=42)
    sabre_res = route_circuit(ir, profile, strategy="sabre", seed=42)

    _assert_coupling_valid(greedy_res.routed_ir, profile)
    _assert_coupling_valid(sabre_res.routed_ir, profile)
    assert sabre_res.swap_count <= greedy_res.swap_count

    qc_sabre = loads(ir_to_qasm(decompose_circuit(sabre_res.routed_ir, profile)))
    verify_logical_equivalence(qc, qc_sabre, sabre_res.initial_mapping, sabre_res.final_mapping)


def test_routing_qccd_two_zone_ion_trap() -> None:
    profile = get_hardware_profile("ion_qccd_16")
    qc = QuantumCircuit(10)
    qc.h(0)
    for i in range(9):
        qc.cx(i, i + 1)
    qc.cx(0, 9)

    ir = qasm_to_ir(dumps(qc))
    res = route_circuit(ir, profile, strategy="sabre", seed=42)
    _assert_coupling_valid(res.routed_ir, profile)
    assert len(res.routing_trace) >= 10


def test_routing_rejects_oversized_circuit() -> None:
    profile = get_hardware_profile("sc_linear_5")
    qc = QuantumCircuit(6)
    qc.h(0)
    ir = qasm_to_ir(dumps(qc))
    with pytest.raises(ValueError, match="only has 5 physical qubits"):
        route_circuit(ir, profile)
