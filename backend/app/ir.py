"""Custom quantum circuit Intermediate Representation (IR) and DAG builder."""

from __future__ import annotations

from dataclasses import dataclass, field
import networkx as nx

from app.models import CircuitStats, SerializedGate


NON_UNITARY_OPS = {"measure", "barrier", "reset"}


@dataclass(frozen=True)
class GateNode:
    """Immutable instruction node inside QuantumCircuitIR."""

    node_id: int
    name: str
    qubits: tuple[int, ...]
    params: tuple[float, ...] = ()
    clbits: tuple[int, ...] = ()
    is_swap: bool = False

    @property
    def is_barrier(self) -> bool:
        return self.name == "barrier"

    @property
    def is_measure(self) -> bool:
        return self.name == "measure"

    @property
    def is_reset(self) -> bool:
        return self.name == "reset"

    @property
    def is_unitary_gate(self) -> bool:
        return self.name not in NON_UNITARY_OPS

    def to_serialized(self) -> SerializedGate:
        return SerializedGate(
            node_id=self.node_id,
            name=self.name,
            qubits=list(self.qubits),
            params=list(self.params),
            clbits=list(self.clbits),
            is_swap=self.is_swap,
        )


@dataclass
class QuantumCircuitIR:
    """Ordered IR of quantum operations with NetworkX dependency DAG construction."""

    num_qubits: int
    num_clbits: int = 0
    ops: list[GateNode] = field(default_factory=list)
    _next_id: int = 0

    def add_op(
        self,
        name: str,
        qubits: tuple[int, ...] | list[int],
        params: tuple[float, ...] | list[float] = (),
        clbits: tuple[int, ...] | list[int] = (),
        is_swap: bool = False,
    ) -> GateNode:
        """Append a new operation to the IR and return its GateNode."""
        q_tuple = tuple(int(q) for q in qubits)
        for q in q_tuple:
            if q < 0 or q >= self.num_qubits:
                raise ValueError(f"Qubit index {q} out of range [0, {self.num_qubits})")
        c_tuple = tuple(int(c) for c in clbits)
        for c in c_tuple:
            if c < 0 or c >= self.num_clbits:
                raise ValueError(f"Clbit index {c} out of range [0, {self.num_clbits})")

        node = GateNode(
            node_id=self._next_id,
            name=name.lower(),
            qubits=q_tuple,
            params=tuple(float(p) for p in params),
            clbits=c_tuple,
            is_swap=is_swap,
        )
        self._next_id += 1
        self.ops.append(node)
        return node

    def copy(self, *, empty: bool = False) -> QuantumCircuitIR:
        """Create a copy of this IR (optionally empty with matching register sizes)."""
        cloned = QuantumCircuitIR(num_qubits=self.num_qubits, num_clbits=self.num_clbits)
        if not empty:
            for op in self.ops:
                cloned.add_op(
                    op.name,
                    op.qubits,
                    op.params,
                    op.clbits,
                    is_swap=op.is_swap,
                )
        return cloned

    def to_dag(self, include_barriers: bool = True) -> nx.DiGraph:
        """Build a directed dependency graph (DAG) across qubit and clbit wires."""
        dag = nx.DiGraph()
        last_on_qubit: dict[int, int] = {}
        last_on_clbit: dict[int, int] = {}

        for op in self.ops:
            if op.is_barrier and not include_barriers:
                continue
            dag.add_node(op.node_id, op=op)
            for q in op.qubits:
                if q in last_on_qubit:
                    dag.add_edge(last_on_qubit[q], op.node_id)
                last_on_qubit[q] = op.node_id
            for c in op.clbits:
                if c in last_on_clbit:
                    dag.add_edge(last_on_clbit[c], op.node_id)
                last_on_clbit[c] = op.node_id
        return dag

    def reversed_ops(self) -> QuantumCircuitIR:
        """Return a new IR with operations in reverse order (for SABRE backward pass)."""
        rev = QuantumCircuitIR(num_qubits=self.num_qubits, num_clbits=self.num_clbits)
        for op in reversed(self.ops):
            rev.add_op(op.name, op.qubits, op.params, op.clbits, is_swap=op.is_swap)
        return rev

    def compute_stats(self) -> CircuitStats:
        """Compute gate counts, SWAP count, overall DAG depth, and 2Q DAG depth."""
        dag = self.to_dag(include_barriers=True)
        depth_at: dict[int, int] = {}
        two_q_depth_at: dict[int, int] = {}

        gate_counts: dict[str, int] = {}
        single_q = 0
        two_q = 0
        multi_q = 0
        swap_count = 0

        for nid in nx.topological_sort(dag):
            op: GateNode = dag.nodes[nid]["op"]
            preds = list(dag.predecessors(nid))
            base_d = max((depth_at[p] for p in preds), default=0)
            base_2q_d = max((two_q_depth_at[p] for p in preds), default=0)

            if op.is_barrier:
                depth_at[nid] = base_d
                two_q_depth_at[nid] = base_2q_d
                continue

            gate_counts[op.name] = gate_counts.get(op.name, 0) + 1

            if op.is_measure or op.is_reset:
                depth_at[nid] = base_d + 1
                two_q_depth_at[nid] = base_2q_d
                continue

            if op.name == "swap" or op.is_swap:
                swap_count += 1

            nq = len(op.qubits)
            if nq == 1:
                single_q += 1
                depth_at[nid] = base_d + 1
                two_q_depth_at[nid] = base_2q_d
            elif nq == 2:
                two_q += 1
                depth_at[nid] = base_d + 1
                two_q_depth_at[nid] = base_2q_d + 1
            else:
                multi_q += 1
                depth_at[nid] = base_d + 1
                two_q_depth_at[nid] = base_2q_d + 1

        total_gates = single_q + two_q + multi_q
        depth = max(depth_at.values(), default=0)
        two_qubit_depth = max(two_q_depth_at.values(), default=0)

        return CircuitStats(
            num_qubits=self.num_qubits,
            num_clbits=self.num_clbits,
            total_gates=total_gates,
            single_qubit_gates=single_q,
            two_qubit_gates=two_q,
            multi_qubit_gates=multi_q,
            swap_count=swap_count,
            depth=depth,
            two_qubit_depth=two_qubit_depth,
            gate_counts=gate_counts,
        )
