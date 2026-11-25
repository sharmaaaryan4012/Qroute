export type Modality = "superconducting" | "trapped_ion" | "neutral_atom";
export type RoutingStrategy = "greedy" | "lookahead";

export interface HardwareProfile {
  id: string;
  name: string;
  modality: Modality;
  description: string;
  num_qubits: number;
  native_1q_gates: string[];
  native_2q_gates: string[];
  edges: [number, number][];
  positions: Record<string, [number, number]>;
  all_to_all: boolean;
  single_qubit_gate_time_ns: number;
  two_qubit_gate_time_ns: number;
  measurement_time_ns: number;
  t1_us: number;
  t2_us: number;
  single_qubit_error: number;
  two_qubit_error: number;
  readout_error: number;
}

export interface CircuitStats {
  num_qubits: number;
  num_clbits: number;
  total_gates: number;
  single_qubit_gates: number;
  two_qubit_gates: number;
  multi_qubit_gates: number;
  swap_count: number;
  depth: number;
  two_qubit_depth: number;
  gate_counts: Record<string, number>;
}

export interface NoiseEstimate {
  estimated_fidelity: number;
  gate_error_fidelity: number;
  decoherence_fidelity: number;
  readout_fidelity: number;
  total_duration_ns: number;
  critical_path_ns: number;
  idle_time_total_ns: number;
  per_qubit_idle_ns: Record<string, number>;
}

export interface CompareEntry {
  hardware_id: string;
  hardware_name: string;
  modality: Modality;
  routing_strategy: string;
  native_2q_gates: string[];
  compiled_stats: CircuitStats;
  swap_count: number;
  active_qubits: number[];
  edge_swap_counts: Record<string, number>;
  noise_estimate: NoiseEstimate;
  compiled_qasm: string;
  pass_timings_ms: Record<string, number>;
}

export interface CompareResponse {
  input_stats: CircuitStats;
  results: CompareEntry[];
}

export interface BenchmarkInfo {
  id: string;
  name: string;
  description: string;
  num_qubits: number;
  category: string;
}

export interface BenchmarkCircuit extends BenchmarkInfo {
  qasm: string;
  stats: CircuitStats;
}
