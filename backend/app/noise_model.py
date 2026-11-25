"""Parallel DAG ASAP scheduler and T1/T2 + gate/readout noise estimator."""

from __future__ import annotations

import math
import networkx as nx

from app.ir import GateNode, QuantumCircuitIR
from app.models import HardwareProfileModel, NoiseEstimate, ScheduledOp


def _gate_duration_ns(op: GateNode, profile: HardwareProfileModel) -> float:
    """Return physical execution duration in nanoseconds for an IR operation."""
    if op.is_barrier:
        return 0.0
    if op.is_measure or op.is_reset:
        return profile.measurement_time_ns
    if len(op.qubits) == 1:
        # Superconducting hardware executes RZ as a zero-duration virtual-Z frame update
        if profile.modality == "superconducting" and op.name == "rz":
            return 0.0
        return profile.single_qubit_gate_time_ns
    if len(op.qubits) == 2:
        if op.name == "swap":
            return 3.0 * profile.two_qubit_gate_time_ns
        return profile.two_qubit_gate_time_ns
    return float(len(op.qubits)) * profile.two_qubit_gate_time_ns


def _gate_fidelity(op: GateNode, profile: HardwareProfileModel) -> float:
    """Return single-operation fidelity factor (1 - error)."""
    if op.is_barrier or op.is_measure or op.is_reset:
        return 1.0
    if len(op.qubits) == 1:
        if profile.modality == "superconducting" and op.name == "rz":
            return 1.0
        return max(0.0, 1.0 - profile.single_qubit_error)
    if len(op.qubits) == 2:
        if op.name == "swap":
            return max(0.0, 1.0 - profile.two_qubit_error) ** 3
        return max(0.0, 1.0 - profile.two_qubit_error)
    return max(0.0, 1.0 - profile.two_qubit_error) ** len(op.qubits)


def estimate_noise_and_runtime(
    ir: QuantumCircuitIR,
    profile: HardwareProfileModel,
    *,
    include_schedule: bool = True,
) -> NoiseEstimate:
    """Schedule circuit DAG with ASAP parallelism and estimate runtime and circuit fidelity."""
    dag = ir.to_dag(include_barriers=True)

    end_time: dict[int, float] = {}
    layer_at: dict[int, int] = {}
    qubit_active_ns: dict[int, float] = {q: 0.0 for q in range(ir.num_qubits)}
    active_qubits: set[int] = set()
    schedule: list[ScheduledOp] = []

    gate_error_fidelity = 1.0
    measure_count = 0

    for nid in nx.topological_sort(dag):
        op: GateNode = dag.nodes[nid]["op"]
        preds = list(dag.predecessors(nid))

        start_ns = max((end_time[p] for p in preds), default=0.0)
        base_layer = max((layer_at[p] for p in preds), default=-1)

        if op.is_barrier:
            end_time[nid] = start_ns
            layer_at[nid] = base_layer
            continue

        dur_ns = _gate_duration_ns(op, profile)
        end_ns = start_ns + dur_ns
        layer = base_layer + 1

        end_time[nid] = end_ns
        layer_at[nid] = layer

        for q in op.qubits:
            active_qubits.add(q)
            qubit_active_ns[q] += dur_ns

        if op.is_measure:
            measure_count += 1
        elif op.is_unitary_gate:
            gate_error_fidelity *= _gate_fidelity(op, profile)

        if include_schedule:
            schedule.append(
                ScheduledOp(
                    node_id=op.node_id,
                    name=op.name,
                    qubits=list(op.qubits),
                    params=list(op.params),
                    layer=layer,
                    start_ns=round(start_ns, 3),
                    end_ns=round(end_ns, 3),
                    duration_ns=round(dur_ns, 3),
                    is_swap=op.is_swap,
                )
            )

    total_duration_ns = max(end_time.values(), default=0.0)

    t1_ns = max(1e-6, profile.t1_us * 1000.0)
    t2_ns = max(1e-6, profile.t2_us * 1000.0)

    per_qubit_idle_ns: dict[int, float] = {}
    decoherence_fidelity = 1.0
    for q in sorted(active_qubits):
        idle_ns = max(0.0, total_duration_ns - qubit_active_ns[q])
        per_qubit_idle_ns[q] = round(idle_ns, 3)
        # Relaxation (T1) and dephasing (T2) decay during idle intervals
        decoherence_fidelity *= math.exp(-idle_ns * (1.0 / (2.0 * t1_ns) + 1.0 / t2_ns))

    idle_time_total_ns = sum(per_qubit_idle_ns.values())
    readout_sites = measure_count if measure_count > 0 else len(active_qubits)
    readout_fidelity = max(0.0, 1.0 - profile.readout_error) ** readout_sites
    estimated_fidelity = gate_error_fidelity * decoherence_fidelity * readout_fidelity

    return NoiseEstimate(
        estimated_fidelity=round(estimated_fidelity, 6),
        gate_error_fidelity=round(gate_error_fidelity, 6),
        decoherence_fidelity=round(decoherence_fidelity, 6),
        readout_fidelity=round(readout_fidelity, 6),
        total_duration_ns=round(total_duration_ns, 3),
        critical_path_ns=round(total_duration_ns, 3),
        idle_time_total_ns=round(idle_time_total_ns, 3),
        per_qubit_idle_ns=per_qubit_idle_ns,
        schedule=schedule,
    )
