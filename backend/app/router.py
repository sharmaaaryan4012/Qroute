"""Greedy and SABRE-style bidirectional lookahead qubit routing implemented from scratch."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import random
import networkx as nx
import numpy as np

from app.decomposer import unroll_multi_qubit_gates
from app.hardware_profiles import build_coupling_graph
from app.ir import GateNode, QuantumCircuitIR
from app.models import HardwareProfileModel, RoutingStep, RoutingStrategy


@dataclass
class RoutingResult:
    """Output artifact from qubit routing."""

    routed_ir: QuantumCircuitIR
    initial_mapping: dict[int, int]
    final_mapping: dict[int, int]
    swap_count: int
    routing_trace: list[RoutingStep]


def _default_connected_mapping(
    ir: QuantumCircuitIR,
    graph: nx.Graph,
) -> dict[int, int]:
    """Place logical qubits on a connected, centrality-ordered subgraph of the hardware."""
    n_log = ir.num_qubits
    if n_log == 0:
        return {}

    # Compute interaction count per logical qubit to put busiest qubits at highest centrality
    interaction_weight: dict[int, int] = {q: 0 for q in range(n_log)}
    for op in ir.ops:
        if op.is_unitary_gate and len(op.qubits) == 2:
            interaction_weight[op.qubits[0]] += 1
            interaction_weight[op.qubits[1]] += 1

    ordered_logical = sorted(range(n_log), key=lambda q: (-interaction_weight[q], q))

    closeness = nx.closeness_centrality(graph)
    start_phys = max(graph.nodes, key=lambda p: (closeness[p], graph.degree(p), -p))

    # BFS outward from start_phys to choose a compact connected physical subset
    selected_phys: list[int] = []
    visited = {start_phys}
    queue = deque([start_phys])
    while queue and len(selected_phys) < n_log:
        curr = queue.popleft()
        selected_phys.append(curr)
        neighbors = sorted(
            graph.neighbors(curr),
            key=lambda p: (-closeness[p], -graph.degree(p), p),
        )
        for nb in neighbors:
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)

    if len(selected_phys) < n_log:
        raise ValueError(
            f"Hardware graph connected component has only {len(selected_phys)} qubits, "
            f"cannot map {n_log} logical qubits"
        )

    # Order selected physical nodes by closeness so busiest logical qubits sit centrally
    selected_phys.sort(key=lambda p: (-closeness[p], -graph.degree(p), p))
    return {log_q: phys_q for log_q, phys_q in zip(ordered_logical, selected_phys)}


def _validate_initial_mapping(
    initial_mapping: dict[int, int],
    n_log: int,
    n_phys: int,
) -> dict[int, int]:
    if len(initial_mapping) != n_log:
        raise ValueError(f"initial_mapping must cover all {n_log} logical qubits")
    used_phys: set[int] = set()
    cleaned: dict[int, int] = {}
    for lq in range(n_log):
        if lq not in initial_mapping:
            raise ValueError(f"Missing logical qubit {lq} in initial_mapping")
        pq = int(initial_mapping[lq])
        if pq < 0 or pq >= n_phys:
            raise ValueError(f"Physical qubit {pq} out of range [0, {n_phys})")
        if pq in used_phys:
            raise ValueError(f"Duplicate physical qubit {pq} in initial_mapping")
        used_phys.add(pq)
        cleaned[lq] = pq
    return cleaned


def _collect_extended_set(
    dag: nx.DiGraph,
    front_layer: list[int],
    lookahead_depth: int,
) -> list[int]:
    """Collect up to `lookahead_depth` upcoming 2-qubit gates reachable from the front layer."""
    if lookahead_depth <= 0 or not front_layer:
        return []
    extended: list[int] = []
    visited = set(front_layer)
    queue: deque[int] = deque()
    for nid in front_layer:
        for succ in dag.successors(nid):
            if succ not in visited:
                visited.add(succ)
                queue.append(succ)

    while queue and len(extended) < lookahead_depth:
        nid = queue.popleft()
        op: GateNode = dag.nodes[nid]["op"]
        if op.is_unitary_gate and len(op.qubits) == 2:
            extended.append(nid)
        for succ in dag.successors(nid):
            if succ not in visited:
                visited.add(succ)
                queue.append(succ)
    return extended


def _apply_swap_to_layout(
    p1: int,
    p2: int,
    log_to_phys: dict[int, int],
    phys_to_log: dict[int, int],
) -> None:
    """In-place swap of two physical qubits in the bidirectional layout maps."""
    l1 = phys_to_log.get(p1)
    l2 = phys_to_log.get(p2)

    if l1 is not None:
        log_to_phys[l1] = p2
        phys_to_log[p2] = l1
    else:
        phys_to_log.pop(p2, None)

    if l2 is not None:
        log_to_phys[l2] = p1
        phys_to_log[p1] = l2
    else:
        phys_to_log.pop(p1, None)


def _route_single_pass(
    ir: QuantumCircuitIR,
    profile: HardwareProfileModel,
    graph: nx.Graph,
    dist_matrix: np.ndarray,
    initial_mapping: dict[int, int],
    strategy: RoutingStrategy,
    lookahead_depth: int,
    lookahead_weight: float,
    decay_delta: float,
    rng: random.Random,
    record_trace: bool = True,
) -> RoutingResult:
    """Execute one forward routing pass (Greedy or SABRE) on a DAG."""
    dag = ir.to_dag(include_barriers=True)
    remaining_preds = {nid: dag.in_degree(nid) for nid in dag.nodes}
    front_layer = sorted(nid for nid, deg in remaining_preds.items() if deg == 0)

    log_to_phys = dict(initial_mapping)
    phys_to_log = {p: l for l, p in log_to_phys.items()}
    routed_ir = QuantumCircuitIR(num_qubits=profile.num_qubits, num_clbits=ir.num_clbits)

    decay = [1.0] * profile.num_qubits
    trace: list[RoutingStep] = []
    step_idx = 0
    swap_count = 0

    def is_executable(op: GateNode) -> bool:
        if not op.is_unitary_gate or len(op.qubits) <= 1:
            return True
        if len(op.qubits) == 2:
            if profile.all_to_all:
                return True
            p0 = log_to_phys[op.qubits[0]]
            p1 = log_to_phys[op.qubits[1]]
            return graph.has_edge(p0, p1)
        raise ValueError(f"Router received {len(op.qubits)}-qubit gate '{op.name}'; unroll first")

    stagnant_swaps = 0
    best_front_dist = float("inf")
    max_stagnant = max(4, 2 * profile.num_qubits)

    while front_layer:
        executable = [nid for nid in front_layer if is_executable(dag.nodes[nid]["op"])]
        if executable:
            # Execute all ready gates deterministically
            exec_set = set(executable)
            front_layer = [nid for nid in front_layer if nid not in exec_set]
            for nid in executable:
                op: GateNode = dag.nodes[nid]["op"]
                phys_qubits = tuple(log_to_phys[q] for q in op.qubits)
                routed_ir.add_op(
                    op.name,
                    phys_qubits,
                    op.params,
                    op.clbits,
                    is_swap=op.is_swap,
                )
                if record_trace and op.is_unitary_gate:
                    trace.append(
                        RoutingStep(
                            step_index=step_idx,
                            action="gate",
                            gate_name=op.name,
                            logical_qubits=list(op.qubits),
                            physical_qubits=list(phys_qubits),
                            mapping_snapshot=dict(log_to_phys),
                        )
                    )
                    step_idx += 1

                for succ in dag.successors(nid):
                    remaining_preds[succ] -= 1
                    if remaining_preds[succ] == 0:
                        front_layer.append(succ)
            front_layer.sort()
            # Reset stagnation & gently cool decay after executing gates
            stagnant_swaps = 0
            best_front_dist = float("inf")
            decay = [1.0] * profile.num_qubits
            continue

        # Front layer is blocked on non-adjacent 2Q gates
        front_2q_ops: list[GateNode] = [
            dag.nodes[nid]["op"]
            for nid in front_layer
            if len(dag.nodes[nid]["op"].qubits) == 2
        ]
        current_min_dist = min(
            float(dist_matrix[log_to_phys[op.qubits[0]], log_to_phys[op.qubits[1]]])
            for op in front_2q_ops
        )
        if current_min_dist < best_front_dist - 1e-9:
            best_front_dist = current_min_dist
            stagnant_swaps = 0
        else:
            stagnant_swaps += 1

        chosen_swap: tuple[int, int] | None = None

        if strategy == "greedy" or stagnant_swaps > max_stagnant:
            # Greedy / escape fallback: pick closest front-layer 2Q gate and step along shortest path
            closest_op = min(
                front_2q_ops,
                key=lambda op: (
                    float(dist_matrix[log_to_phys[op.qubits[0]], log_to_phys[op.qubits[1]]]),
                    op.node_id,
                ),
            )
            p_u = log_to_phys[closest_op.qubits[0]]
            p_v = log_to_phys[closest_op.qubits[1]]
            path = nx.shortest_path(graph, source=p_u, target=p_v)
            chosen_swap = (path[0], path[1])
        else:
            # SABRE lookahead heuristic
            front_phys_qubits = {
                log_to_phys[q]
                for op in front_2q_ops
                for q in op.qubits
            }
            candidate_edges: set[tuple[int, int]] = set()
            for pq in front_phys_qubits:
                for nb in graph.neighbors(pq):
                    edge = (pq, nb) if pq < nb else (nb, pq)
                    candidate_edges.add(edge)

            extended_ids = _collect_extended_set(dag, front_layer, lookahead_depth)
            extended_ops = [dag.nodes[nid]["op"] for nid in extended_ids]

            best_score = float("inf")
            best_candidates: list[tuple[int, int]] = []

            for p1, p2 in sorted(candidate_edges):
                _apply_swap_to_layout(p1, p2, log_to_phys, phys_to_log)

                front_cost = sum(
                    float(dist_matrix[log_to_phys[op.qubits[0]], log_to_phys[op.qubits[1]]])
                    for op in front_2q_ops
                ) / len(front_2q_ops)

                ext_cost = 0.0
                if extended_ops:
                    ext_cost = (
                        sum(
                            float(dist_matrix[log_to_phys[op.qubits[0]], log_to_phys[op.qubits[1]]])
                            for op in extended_ops
                        )
                        / len(extended_ops)
                    )

                score = max(decay[p1], decay[p2]) * (front_cost + lookahead_weight * ext_cost)

                # Undo tentative swap
                _apply_swap_to_layout(p1, p2, log_to_phys, phys_to_log)

                if score < best_score - 1e-9:
                    best_score = score
                    best_candidates = [(p1, p2)]
                elif abs(score - best_score) <= 1e-9:
                    best_candidates.append((p1, p2))

            chosen_swap = rng.choice(best_candidates)

        p1, p2 = chosen_swap
        _apply_swap_to_layout(p1, p2, log_to_phys, phys_to_log)
        decay[p1] += decay_delta
        decay[p2] += decay_delta

        routed_ir.add_op("swap", (p1, p2), is_swap=True)
        swap_count += 1
        if record_trace:
            trace.append(
                RoutingStep(
                    step_index=step_idx,
                    action="swap",
                    gate_name="swap",
                    logical_qubits=[
                        phys_to_log.get(p1, -1),
                        phys_to_log.get(p2, -1),
                    ],
                    physical_qubits=[p1, p2],
                    mapping_snapshot=dict(log_to_phys),
                )
            )
            step_idx += 1

    return RoutingResult(
        routed_ir=routed_ir,
        initial_mapping=dict(initial_mapping),
        final_mapping=dict(log_to_phys),
        swap_count=swap_count,
        routing_trace=trace,
    )


def route_circuit(
    ir: QuantumCircuitIR,
    profile: HardwareProfileModel,
    *,
    strategy: RoutingStrategy = "sabre",
    lookahead_depth: int = 20,
    lookahead_weight: float = 0.5,
    decay_delta: float = 0.001,
    initial_mapping: dict[int, int] | None = None,
    seed: int | None = 42,
) -> RoutingResult:
    """Route a QuantumCircuitIR onto a hardware topology using Greedy or SABRE routing."""
    if ir.num_qubits > profile.num_qubits:
        raise ValueError(
            f"Circuit requires {ir.num_qubits} qubits, but hardware '{profile.id}' "
            f"only has {profile.num_qubits} physical qubits."
        )

    # Ensure no >= 3Q gates remain before 2Q coupling routing
    prepared_ir = unroll_multi_qubit_gates(ir)
    graph = build_coupling_graph(profile)

    if profile.all_to_all:
        init_map = (
            _validate_initial_mapping(initial_mapping, prepared_ir.num_qubits, profile.num_qubits)
            if initial_mapping is not None
            else {i: i for i in range(prepared_ir.num_qubits)}
        )
        dist_matrix = np.ones((profile.num_qubits, profile.num_qubits)) - np.eye(profile.num_qubits)
        return _route_single_pass(
            prepared_ir,
            profile,
            graph,
            dist_matrix,
            init_map,
            strategy=strategy,
            lookahead_depth=lookahead_depth,
            lookahead_weight=lookahead_weight,
            decay_delta=decay_delta,
            rng=random.Random(seed),
            record_trace=True,
        )

    dist_matrix = nx.floyd_warshall_numpy(graph, nodelist=range(profile.num_qubits))
    rng = random.Random(seed)

    if initial_mapping is not None:
        init_map = _validate_initial_mapping(
            initial_mapping, prepared_ir.num_qubits, profile.num_qubits
        )
        return _route_single_pass(
            prepared_ir,
            profile,
            graph,
            dist_matrix,
            init_map,
            strategy=strategy,
            lookahead_depth=lookahead_depth,
            lookahead_weight=lookahead_weight,
            decay_delta=decay_delta,
            rng=rng,
            record_trace=True,
        )

    base_map = _default_connected_mapping(prepared_ir, graph)
    if strategy == "greedy":
        return _route_single_pass(
            prepared_ir,
            profile,
            graph,
            dist_matrix,
            base_map,
            strategy="greedy",
            lookahead_depth=lookahead_depth,
            lookahead_weight=lookahead_weight,
            decay_delta=decay_delta,
            rng=rng,
            record_trace=True,
        )

    # SABRE Bidirectional Layout Search (Forward -> Backward -> Forward)
    # Candidate 1: direct forward from centrality mapping
    fwd1 = _route_single_pass(
        prepared_ir,
        profile,
        graph,
        dist_matrix,
        base_map,
        strategy="sabre",
        lookahead_depth=lookahead_depth,
        lookahead_weight=lookahead_weight,
        decay_delta=decay_delta,
        rng=random.Random(seed),
        record_trace=True,
    )

    if fwd1.swap_count == 0:
        return fwd1

    # Backward pass starting from fwd1.final_mapping
    rev_ir = prepared_ir.reversed_ops()
    bwd = _route_single_pass(
        rev_ir,
        profile,
        graph,
        dist_matrix,
        fwd1.final_mapping,
        strategy="sabre",
        lookahead_depth=lookahead_depth,
        lookahead_weight=lookahead_weight,
        decay_delta=decay_delta,
        rng=random.Random(seed),
        record_trace=False,
    )

    # Forward pass starting from refined initial mapping bwd.final_mapping
    fwd2 = _route_single_pass(
        prepared_ir,
        profile,
        graph,
        dist_matrix,
        bwd.final_mapping,
        strategy="sabre",
        lookahead_depth=lookahead_depth,
        lookahead_weight=lookahead_weight,
        decay_delta=decay_delta,
        rng=random.Random(seed),
        record_trace=True,
    )

    candidates = [fwd1, fwd2]

    # One additional trivial-seed bidirectional trial for layout diversity
    trivial_map = {i: i for i in range(prepared_ir.num_qubits)}
    if trivial_map != base_map and trivial_map != bwd.final_mapping:
        tfwd1 = _route_single_pass(
            prepared_ir,
            profile,
            graph,
            dist_matrix,
            trivial_map,
            strategy="sabre",
            lookahead_depth=lookahead_depth,
            lookahead_weight=lookahead_weight,
            decay_delta=decay_delta,
            rng=random.Random(seed),
            record_trace=False,
        )
        tbwd = _route_single_pass(
            rev_ir,
            profile,
            graph,
            dist_matrix,
            tfwd1.final_mapping,
            strategy="sabre",
            lookahead_depth=lookahead_depth,
            lookahead_weight=lookahead_weight,
            decay_delta=decay_delta,
            rng=random.Random(seed),
            record_trace=False,
        )
        tfwd2 = _route_single_pass(
            prepared_ir,
            profile,
            graph,
            dist_matrix,
            tbwd.final_mapping,
            strategy="sabre",
            lookahead_depth=lookahead_depth,
            lookahead_weight=lookahead_weight,
            decay_delta=decay_delta,
            rng=random.Random(seed),
            record_trace=True,
        )
        candidates.append(tfwd2)

    return min(
        candidates,
        key=lambda res: (res.swap_count, res.routed_ir.compute_stats().two_qubit_depth),
    )
