"""Tests for native gate decomposition, SU(2) Euler synthesis, and peephole optimization."""

from __future__ import annotations

import math
import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.qasm2 import dumps, loads
from qiskit.quantum_info import Operator, random_unitary

from app.decomposer import decompose_circuit, synthesize_1q_native, unitary_to_zyz
from app.hardware_profiles import get_hardware_profile
from app.optimizer import optimize_circuit
from app.parser import ir_to_qasm, qasm_to_ir


def _assert_all_native(ir, profile) -> None:
    allowed_1q = {g.lower() for g in profile.native_1q_gates}
    allowed_2q = {g.lower() for g in profile.native_2q_gates}
    for op in ir.ops:
        if not op.is_unitary_gate:
            continue
        if len(op.qubits) == 1:
            assert op.name in allowed_1q, f"Non-native 1Q gate {op.name} for {profile.id}"
        elif len(op.qubits) == 2:
            assert op.name in allowed_2q, f"Non-native 2Q gate {op.name} for {profile.id}"
        else:
            pytest.fail(f"Unexpected {len(op.qubits)}-qubit gate {op.name}")


def test_zyz_and_1q_native_synthesis_random_unitaries() -> None:
    rng = np.random.default_rng(12345)
    for _ in range(25):
        u_mat = random_unitary(2, seed=int(rng.integers(0, 100000))).data
        phi, theta, lam = unitary_to_zyz(u_mat)

        qc_ref = QuantumCircuit(1)
        qc_ref.unitary(u_mat, [0])

        for hw_id in ("sc_heavy_hex_27", "na_rydberg_25", "ion_all_to_all_11"):
            profile = get_hardware_profile(hw_id)
            ops = synthesize_1q_native(u_mat, profile.native_1q_gates)
            qc_synth = QuantumCircuit(1)
            for name, params in ops:
                assert name in profile.native_1q_gates
                if name == "rx":
                    qc_synth.rx(params[0], 0)
                elif name == "ry":
                    qc_synth.ry(params[0], 0)
                elif name == "rz":
                    qc_synth.rz(params[0], 0)
                elif name == "sx":
                    qc_synth.sx(0)
                elif name == "x":
                    qc_synth.x(0)
            assert Operator(qc_synth).equiv(Operator(qc_ref)), (
                f"1Q synthesis mismatch for {hw_id}: {phi, theta, lam} -> {ops}"
            )


@pytest.mark.parametrize("hw_id", ["sc_heavy_hex_27", "sc_grid_16", "ion_all_to_all_11", "na_rydberg_25"])
def test_2q_gates_decompose_to_native_and_preserve_unitary(hw_id: str) -> None:
    profile = get_hardware_profile(hw_id)

    qc = QuantumCircuit(2)
    qc.h(0)
    qc.t(1)
    qc.cx(0, 1)
    qc.cz(1, 0)
    qc.cy(0, 1)
    qc.ch(1, 0)
    qc.rxx(0.73, 0, 1)
    qc.ryy(-0.41, 0, 1)
    qc.rzz(1.12, 0, 1)
    qc.cp(0.55, 0, 1)
    qc.crx(0.37, 0, 1)
    qc.cry(-0.62, 1, 0)
    qc.crz(0.89, 0, 1)
    qc.iswap(0, 1)
    qc.swap(0, 1)

    in_qasm = dumps(qc)
    ir = qasm_to_ir(in_qasm)
    decomposed = decompose_circuit(ir, profile)
    _assert_all_native(decomposed, profile)

    out_qasm = ir_to_qasm(decomposed)
    qc_out = loads(out_qasm)
    assert Operator(qc_out).equiv(Operator(qc)), f"Unitary mismatch on {hw_id}"


@pytest.mark.parametrize("hw_id", ["sc_heavy_hex_27", "ion_all_to_all_11", "na_rydberg_25"])
def test_3q_toffoli_and_fredkin_unrolling_preserves_unitary(hw_id: str) -> None:
    profile = get_hardware_profile(hw_id)

    qc = QuantumCircuit(3)
    qc.h(0)
    qc.rx(0.4, 1)
    qc.ccx(0, 1, 2)
    qc.ry(0.8, 2)
    qc.cswap(2, 0, 1)

    in_qasm = dumps(qc)
    ir = qasm_to_ir(in_qasm)
    decomposed = decompose_circuit(ir, profile)
    _assert_all_native(decomposed, profile)

    out_qasm = ir_to_qasm(decomposed)
    qc_out = loads(out_qasm)
    assert Operator(qc_out).equiv(Operator(qc)), f"3Q unitary mismatch on {hw_id}"


def test_optimizer_cancels_redundant_gates_and_preserves_unitary() -> None:
    # Construct a circuit with cancellations, commutation-enabled merges, and RXX merges
    qc = QuantumCircuit(2)
    qc.rx(0.5, 0)
    qc.rx(-0.5, 0)  # cancels to I
    qc.rz(0.7, 0)
    qc.cz(0, 1)
    qc.rz(-0.7, 0)  # commutes with cz and cancels rz(0.7)!
    qc.cx(0, 1)
    qc.cx(0, 1)  # adjacent cx-cx cancels
    qc.rxx(0.4, 0, 1)
    qc.rxx(0.6, 0, 1)  # merges to rxx(1.0)
    qc.h(1)
    qc.h(1)  # cancels

    # Test on ion_all_to_all_11 (rxx native) and sc_grid_16 (cz native)
    for hw_id in ("ion_all_to_all_11", "sc_grid_16", "sc_heavy_hex_27"):
        profile = get_hardware_profile(hw_id)
        ir = qasm_to_ir(dumps(qc))
        decomposed = decompose_circuit(ir, profile)
        optimized = optimize_circuit(decomposed, profile)

        _assert_all_native(optimized, profile)
        assert optimized.compute_stats().total_gates <= decomposed.compute_stats().total_gates

        qc_opt = loads(ir_to_qasm(optimized))
        assert Operator(qc_opt).equiv(Operator(qc)), f"Optimizer broke unitary on {hw_id}"

    # Specifically verify rxx merging on ion hardware reduces 2Q count to 1
    ion = get_hardware_profile("ion_all_to_all_11")
    qc_rxx = QuantumCircuit(2)
    qc_rxx.rxx(0.4, 0, 1)
    qc_rxx.rxx(0.6, 0, 1)
    opt_rxx = optimize_circuit(decompose_circuit(qasm_to_ir(dumps(qc_rxx)), ion), ion)
    assert opt_rxx.compute_stats().two_qubit_gates == 1
    assert math.isclose(opt_rxx.ops[0].params[0], 1.0, rel_tol=1e-7)
