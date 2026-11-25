"""Pydantic schemas for QRoute hardware profiles, circuits, compilation, and metrics."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

Modality = Literal["superconducting", "trapped_ion", "neutral_atom"]
RoutingStrategy = Literal["greedy", "sabre", "lookahead"]


class HardwareProfileModel(BaseModel):
    """Cross-modality quantum hardware specification."""

    id: str
    name: str
    modality: Modality
    description: str
    num_qubits: int
    native_1q_gates: list[str]
    native_2q_gates: list[str]
    edges: list[tuple[int, int]]
    positions: dict[int, tuple[float, float]]
    all_to_all: bool = False
    single_qubit_gate_time_ns: float
    two_qubit_gate_time_ns: float
    measurement_time_ns: float
    t1_us: float
    t2_us: float
    single_qubit_error: float
    two_qubit_error: float
    readout_error: float
    shuttle_speed_um_per_us: float | None = None
    reconfigurable: bool = False


class CircuitStats(BaseModel):
    """Quantitative metrics for a quantum circuit IR."""

    num_qubits: int
    num_clbits: int
    total_gates: int
    single_qubit_gates: int
    two_qubit_gates: int
    multi_qubit_gates: int = 0
    swap_count: int = 0
    depth: int
    two_qubit_depth: int
    gate_counts: dict[str, int] = Field(default_factory=dict)


class RoutingStep(BaseModel):
    """Single step recorded during logical-to-physical circuit routing."""

    step_index: int
    action: Literal["gate", "swap"]
    gate_name: str
    logical_qubits: list[int]
    physical_qubits: list[int]
    mapping_snapshot: dict[int, int]


class ScheduledOp(BaseModel):
    """ASAP-scheduled operation inside the parallel execution DAG."""

    node_id: int
    name: str
    qubits: list[int]
    params: list[float] = Field(default_factory=list)
    layer: int
    start_ns: float
    end_ns: float
    duration_ns: float
    is_swap: bool = False


class NoiseEstimate(BaseModel):
    """Parallel DAG runtime, idle decoherence, and fidelity estimation."""

    estimated_fidelity: float
    gate_error_fidelity: float
    decoherence_fidelity: float
    readout_fidelity: float
    total_duration_ns: float
    critical_path_ns: float
    idle_time_total_ns: float
    per_qubit_idle_ns: dict[int, float] = Field(default_factory=dict)
    schedule: list[ScheduledOp] = Field(default_factory=list)


class SerializedGate(BaseModel):
    """JSON representation of a compiled circuit instruction."""

    node_id: int
    name: str
    qubits: list[int]
    params: list[float] = Field(default_factory=list)
    clbits: list[int] = Field(default_factory=list)
    is_swap: bool = False


class CompileRequest(BaseModel):
    """Request payload for compiling an OpenQASM 2.0 circuit onto target hardware."""

    qasm: str
    hardware_id: str
    routing_strategy: RoutingStrategy = "sabre"
    sabre_lookahead_depth: int = Field(default=20, ge=0, le=100)
    sabre_lookahead_weight: float = Field(default=0.5, ge=0.0, le=5.0)
    sabre_decay_delta: float = Field(default=0.001, ge=0.0, le=0.5)
    optimize: bool = True
    decompose: bool = True
    seed: int | None = 42
    initial_mapping: dict[int, int] | None = None


class CompileResponse(BaseModel):
    """Full compilation artifact including routed/compiled QASM, stats, and noise."""

    hardware_id: str
    hardware_name: str
    modality: Modality
    routing_strategy: RoutingStrategy
    input_qasm: str
    routed_qasm: str
    compiled_qasm: str
    initial_mapping: dict[int, int]
    final_mapping: dict[int, int]
    input_stats: CircuitStats
    routed_stats: CircuitStats
    compiled_stats: CircuitStats
    inserted_swaps: int = 0
    noise_estimate: NoiseEstimate
    routing_trace: list[RoutingStep]
    compiled_gates: list[SerializedGate]
    pass_timings_ms: dict[str, float]


class CompareRequest(BaseModel):
    """Compile the same circuit across multiple hardware profiles and/or strategies."""

    qasm: str
    hardware_ids: list[str] | None = None
    routing_strategy: RoutingStrategy = "sabre"
    optimize: bool = True
    seed: int | None = 42


class CompareEntry(BaseModel):
    """Summary entry for cross-modality hardware comparison."""

    hardware_id: str
    hardware_name: str
    modality: Modality
    routing_strategy: RoutingStrategy
    native_2q_gates: list[str] = Field(default_factory=list)
    compiled_stats: CircuitStats
    swap_count: int
    active_qubits: list[int] = Field(default_factory=list)
    edge_swap_counts: dict[str, int] = Field(default_factory=dict)
    noise_estimate: NoiseEstimate
    compiled_qasm: str
    pass_timings_ms: dict[str, float]


class CompareResponse(BaseModel):
    """Comparison results across multiple quantum hardware targets."""

    input_stats: CircuitStats
    results: list[CompareEntry]


class BenchmarkInfo(BaseModel):
    """Metadata summary for a preset quantum benchmark circuit."""

    id: str
    name: str
    description: str
    num_qubits: int
    category: str


class BenchmarkCircuitResponse(BenchmarkInfo):
    """Preset benchmark circuit including OpenQASM 2.0 source and circuit stats."""

    qasm: str
    stats: CircuitStats
