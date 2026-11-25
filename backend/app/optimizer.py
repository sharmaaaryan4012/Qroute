"""Peephole circuit optimizer preserving hardware-native gate sets."""

from __future__ import annotations

import math
import numpy as np

from app.decomposer import (
    is_identity_1q,
    normalize_angle,
    single_qubit_matrix,
    synthesize_1q_native,
)
from app.ir import GateNode, QuantumCircuitIR
from app.models import HardwareProfileModel

_EPS = 1e-9


def _commutes_1q_with_2q(gate_1q: str, qubit_role: int, gate_2q: str) -> bool:
    """Return True if a 1Q gate on qubit_role (0 or 1) commutes with gate_2q."""
    if gate_1q == "rz":
        if gate_2q in ("cz", "rzz"):
            return True
        if gate_2q == "cx" and qubit_role == 0:
            return True
    if gate_1q == "rx":
        if gate_2q == "rxx":
            return True
        if gate_2q == "cx" and qubit_role == 1:
            return True
    return False


def _commute_rotations_pass(ops: list[GateNode]) -> list[GateNode]:
    """Push commuting 1Q rotations past 2Q gates when an adjacent same-axis 1Q gate awaits."""
    cur = list(ops)
    changed = True
    while changed:
        changed = False
        i = 0
        while i + 2 < len(cur):
            g0 = cur[i]
            # Look for pattern: 1Q rotation -> 2Q gate on that qubit -> matching 1Q rotation
            # (ignoring ops on disjoint qubits in between is handled by DAG; here we check direct wire neighbors)
            if g0.is_unitary_gate and len(g0.qubits) == 1 and g0.name in ("rz", "rx"):
                q = g0.qubits[0]
                # Find next op touching q
                j = i + 1
                while j < len(cur) and q not in cur[j].qubits:
                    j += 1
                if j < len(cur):
                    g2 = cur[j]
                    if g2.is_unitary_gate and len(g2.qubits) == 2:
                        role = 0 if g2.qubits[0] == q else 1
                        if _commutes_1q_with_2q(g0.name, role, g2.name):
                            # Find next op touching q after g2
                            k = j + 1
                            while k < len(cur) and q not in cur[k].qubits:
                                k += 1
                            if k < len(cur) and cur[k].name == g0.name and cur[k].qubits == (q,):
                                # Merge g0 into cur[k] by removing g0 and updating cur[k]
                                merged_angle = normalize_angle(g0.params[0] + cur[k].params[0])
                                cur[k] = GateNode(
                                    node_id=cur[k].node_id,
                                    name=cur[k].name,
                                    qubits=(q,),
                                    params=(merged_angle,),
                                )
                                cur.pop(i)
                                changed = True
                                continue
            i += 1
    return cur


def _fold_1q_runs(
    ops: list[GateNode],
    num_qubits: int,
    native_1q_gates: list[str],
) -> list[GateNode]:
    """Fuse maximal per-qubit 1Q gate chains and re-synthesize minimally in native basis."""
    new_ops: list[GateNode] = []
    pending: dict[int, list[GateNode]] = {q: [] for q in range(num_qubits)}

    def flush(q: int) -> None:
        chain = pending[q]
        if not chain:
            return
        pending[q] = []

        mat = np.eye(2, dtype=np.complex128)
        for g in chain:
            mat = single_qubit_matrix(g.name, g.params) @ mat

        if is_identity_1q(mat):
            return

        synth = synthesize_1q_native(mat, native_1q_gates)
        if len(synth) <= len(chain):
            for idx, (g_name, g_params) in enumerate(synth):
                new_ops.append(
                    GateNode(
                        node_id=chain[min(idx, len(chain) - 1)].node_id,
                        name=g_name,
                        qubits=(q,),
                        params=g_params,
                    )
                )
        else:
            new_ops.extend(chain)

    for op in ops:
        if op.is_unitary_gate and len(op.qubits) == 1:
            pending[op.qubits[0]].append(op)
        else:
            for q in op.qubits:
                flush(q)
            new_ops.append(op)

    for q in range(num_qubits):
        flush(q)

    return new_ops


def _cancel_adjacent_2q(ops: list[GateNode]) -> list[GateNode]:
    """Cancel adjacent self-inverse 2Q pairs (cx-cx, cz-cz, swap-swap) and merge rxx-rxx."""
    n = len(ops)
    removed = [False] * n
    replaced: dict[int, GateNode] = {}

    # Map each qubit to its ordered list of op indices
    for i in range(n):
        if removed[i]:
            continue
        op1 = replaced.get(i, ops[i])
        if not op1.is_unitary_gate or len(op1.qubits) != 2:
            continue

        q0, q1 = op1.qubits
        # Find the immediate next op touching q0 and the immediate next op touching q1
        next_q0 = None
        for j in range(i + 1, n):
            if removed[j]:
                continue
            if q0 in ops[j].qubits:
                next_q0 = j
                break
        next_q1 = None
        for j in range(i + 1, n):
            if removed[j]:
                continue
            if q1 in ops[j].qubits:
                next_q1 = j
                break

        if next_q0 is None or next_q0 != next_q1:
            continue

        j = next_q0
        op2 = replaced.get(j, ops[j])
        if not op2.is_unitary_gate or len(op2.qubits) != 2:
            continue

        if op1.name == "cx" and op2.name == "cx" and op1.qubits == op2.qubits:
            removed[i] = True
            removed[j] = True
        elif op1.name in ("cz", "swap") and op2.name == op1.name and set(op1.qubits) == set(op2.qubits):
            removed[i] = True
            removed[j] = True
        elif op1.name in ("rxx", "rzz") and op2.name == op1.name and set(op1.qubits) == set(op2.qubits):
            theta = (op1.params[0] + op2.params[0]) % (4.0 * math.pi)
            if theta > 2.0 * math.pi:
                theta -= 4.0 * math.pi
            removed[i] = True
            if abs(theta) < _EPS:
                removed[j] = True
            else:
                replaced[j] = GateNode(
                    node_id=op2.node_id,
                    name=op1.name,
                    qubits=op2.qubits,
                    params=(float(theta),),
                )

    result: list[GateNode] = []
    for i in range(n):
        if not removed[i]:
            result.append(replaced.get(i, ops[i]))
    return result


def optimize_circuit(
    ir: QuantumCircuitIR,
    profile: HardwareProfileModel,
    *,
    max_iterations: int = 8,
) -> QuantumCircuitIR:
    """Iteratively run peephole optimization passes in the hardware's native gate set."""
    ops = list(ir.ops)

    for _ in range(max_iterations):
        before_sig = [(op.name, op.qubits, tuple(round(p, 9) for p in op.params)) for op in ops]

        ops = _fold_1q_runs(ops, ir.num_qubits, profile.native_1q_gates)
        ops = _cancel_adjacent_2q(ops)
        ops = _commute_rotations_pass(ops)
        ops = _fold_1q_runs(ops, ir.num_qubits, profile.native_1q_gates)

        after_sig = [(op.name, op.qubits, tuple(round(p, 9) for p in op.params)) for op in ops]
        if before_sig == after_sig:
            break

    optimized = ir.copy(empty=True)
    for op in ops:
        optimized.add_op(op.name, op.qubits, op.params, op.clbits, is_swap=op.is_swap)
    return optimized
