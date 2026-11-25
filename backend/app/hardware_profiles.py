"""Cross-modality quantum hardware profiles (Superconducting, Trapped-Ion, Neutral-Atom)."""

from __future__ import annotations

import math
import networkx as nx

from app.models import HardwareProfileModel


def _build_heavy_hex_27() -> tuple[list[tuple[int, int]], dict[int, tuple[float, float]]]:
    """Build a 27-qubit IBM Falcon-style heavy-hex coupling graph and 2D coordinates."""
    edges = [
        # Top row + bridges
        (0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6),
        (1, 7), (3, 8), (5, 9),
        # Middle row
        (7, 11), (8, 13), (9, 15),
        (10, 11), (11, 12), (12, 13), (13, 14), (14, 15), (15, 16),
        (10, 17), (12, 18), (14, 19), (16, 20),
        # Bottom row
        (17, 21), (18, 23), (19, 25), (20, 26),
        (21, 22), (22, 23), (23, 24), (24, 25), (25, 26),
    ]
    positions = {
        0: (0.0, 0.0), 1: (1.0, 0.0), 2: (2.0, 0.0), 3: (3.0, 0.0), 4: (4.0, 0.0), 5: (5.0, 0.0), 6: (6.0, 0.0),
        7: (1.0, 1.0), 8: (3.0, 1.0), 9: (5.0, 1.0),
        10: (0.0, 2.0), 11: (1.0, 2.0), 12: (2.0, 2.0), 13: (3.0, 2.0), 14: (4.0, 2.0), 15: (5.0, 2.0), 16: (6.0, 2.0),
        17: (0.0, 3.0), 18: (2.0, 3.0), 19: (4.0, 3.0), 20: (6.0, 3.0),
        21: (0.0, 4.0), 22: (1.0, 4.0), 23: (2.0, 4.0), 24: (3.0, 4.0), 25: (4.0, 4.0), 26: (5.0, 4.0),
    }
    # Shift 26 slightly right for clean planar spacing
    positions[26] = (6.0, 4.0)
    return edges, positions


def _build_grid_edges(rows: int, cols: int) -> tuple[list[tuple[int, int]], dict[int, tuple[float, float]]]:
    """Build a 2D nearest-neighbor rectangular grid graph."""
    edges: list[tuple[int, int]] = []
    positions: dict[int, tuple[float, float]] = {}
    for r in range(rows):
        for c in range(cols):
            q = r * cols + c
            positions[q] = (float(c), float(r))
            if c + 1 < cols:
                edges.append((q, r * cols + (c + 1)))
            if r + 1 < rows:
                edges.append((q, (r + 1) * cols + c))
    return edges, positions


def _build_rydberg_array(rows: int, cols: int, blockade_radius: float = 1.5) -> tuple[list[tuple[int, int]], dict[int, tuple[float, float]]]:
    """Build a 2D optical-tweezer neutral-atom array with Rydberg blockade radius edges."""
    positions: dict[int, tuple[float, float]] = {}
    for r in range(rows):
        for c in range(cols):
            q = r * cols + c
            positions[q] = (float(c) * 4.0, float(r) * 4.0)  # 4 um atom spacing

    edges: list[tuple[int, int]] = []
    scaled_radius = blockade_radius * 4.0 + 1e-6
    n = rows * cols
    for i in range(n):
        x1, y1 = positions[i]
        for j in range(i + 1, n):
            x2, y2 = positions[j]
            if math.hypot(x2 - x1, y2 - y1) <= scaled_radius:
                edges.append((i, j))
    return edges, positions


def _build_complete_graph(n: int) -> tuple[list[tuple[int, int]], dict[int, tuple[float, float]]]:
    """Build an all-to-all K_n coupling graph arranged in a circle/chain."""
    edges = [(i, j) for i in range(n) for j in range(i + 1, n)]
    positions = {
        i: (
            3.0 + 2.5 * math.cos(2.0 * math.pi * i / n),
            3.0 + 2.5 * math.sin(2.0 * math.pi * i / n),
        )
        for i in range(n)
    }
    return edges, positions


def _build_ion_qccd_16() -> tuple[list[tuple[int, int]], dict[int, tuple[float, float]]]:
    """Build a 2-zone QCCD trapped-ion architecture: two K_8 interaction zones bridged at (7, 8) and (6, 9)."""
    edges: list[tuple[int, int]] = []
    positions: dict[int, tuple[float, float]] = {}
    for i in range(8):
        positions[i] = (float(i % 4), float(i // 4))
        for j in range(i + 1, 8):
            edges.append((i, j))
    for i in range(8, 16):
        local = i - 8
        positions[i] = (float(local % 4) + 6.0, float(local // 4))
        for j in range(i + 1, 16):
            edges.append((i, j))
    # Inter-zone shuttle/junction links
    edges.extend([(3, 8), (7, 12)])
    return edges, positions


def _build_brickwork_16() -> tuple[list[tuple[int, int]], dict[int, tuple[float, float]]]:
    """Build a 16-qubit sparse heavy-square/brickwork superconducting coupling graph."""
    edges: list[tuple[int, int]] = []
    positions: dict[int, tuple[float, float]] = {}
    for r in range(4):
        for c in range(4):
            q = r * 4 + c
            positions[q] = (float(c), float(r))
            if c + 1 < 4:
                edges.append((q, r * 4 + (c + 1)))
    # Alternating vertical rungs to form a sparse brickwork (degree 2-3)
    for r in range(3):
        for c in range(4):
            if (r + c) % 2 == 0:
                edges.append((r * 4 + c, (r + 1) * 4 + c))
    return edges, positions


def _create_profiles() -> dict[str, HardwareProfileModel]:
    sc16_edges, sc16_pos = _build_brickwork_16()
    ion16_edges, ion16_pos = _build_complete_graph(16)
    na16_edges, na16_pos = _build_rydberg_array(4, 4, blockade_radius=1.45)

    hh_edges, hh_pos = _build_heavy_hex_27()
    grid_edges, grid_pos = _build_grid_edges(4, 4)
    lin_edges = [(i, i + 1) for i in range(4)]
    lin_pos = {i: (float(i), 0.0) for i in range(5)}
    ion_edges, ion_pos = _build_complete_graph(11)
    qccd_edges, qccd_pos = _build_ion_qccd_16()
    na_edges, na_pos = _build_rydberg_array(5, 5, blockade_radius=1.45)

    profiles = [
        HardwareProfileModel(
            id="sc_16",
            name="Superconducting (16q)",
            modality="superconducting",
            description=(
                "16-qubit sparse brickwork transmon processor with native CX and RZ/SX/X gates."
            ),
            num_qubits=16,
            native_1q_gates=["rz", "sx", "x"],
            native_2q_gates=["cx"],
            edges=sc16_edges,
            positions=sc16_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=35.0,
            two_qubit_gate_time_ns=300.0,
            measurement_time_ns=1000.0,
            t1_us=180.0,
            t2_us=140.0,
            single_qubit_error=2.5e-4,
            two_qubit_error=7.5e-3,
            readout_error=1.5e-2,
        ),
        HardwareProfileModel(
            id="ion_16",
            name="Trapped-Ion (16q)",
            modality="trapped_ion",
            description=(
                "16-qubit Yb+ ion chain with all-to-all connectivity and native RZZ entangling gates."
            ),
            num_qubits=16,
            native_1q_gates=["rx", "ry", "rz"],
            native_2q_gates=["rzz"],
            edges=ion16_edges,
            positions=ion16_pos,
            all_to_all=True,
            single_qubit_gate_time_ns=10_000.0,
            two_qubit_gate_time_ns=180_000.0,
            measurement_time_ns=100_000.0,
            t1_us=10_000_000.0,
            t2_us=1_000_000.0,
            single_qubit_error=1.5e-4,
            two_qubit_error=3.0e-3,
            readout_error=4.0e-3,
            shuttle_speed_um_per_us=None,
            reconfigurable=False,
        ),
        HardwareProfileModel(
            id="na_16",
            name="Neutral-Atom (16q)",
            modality="neutral_atom",
            description=(
                "16-qubit 4x4 optical-tweezer Rydberg array with diagonal blockade edges and native CZ gates."
            ),
            num_qubits=16,
            native_1q_gates=["rx", "ry", "rz"],
            native_2q_gates=["cz"],
            edges=na16_edges,
            positions=na16_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=1_000.0,
            two_qubit_gate_time_ns=400.0,
            measurement_time_ns=50_000.0,
            t1_us=4_000_000.0,
            t2_us=1_500_000.0,
            single_qubit_error=3.0e-4,
            two_qubit_error=5.0e-3,
            readout_error=1.0e-2,
            shuttle_speed_um_per_us=0.55,
            reconfigurable=True,
        ),
        HardwareProfileModel(
            id="sc_heavy_hex_27",
            name="Superconducting Heavy-Hex 27Q",
            modality="superconducting",
            description=(
                "IBM Falcon-class 27-qubit transmon processor with sparse heavy-hexagonal "
                "connectivity, fast microwave/cross-resonance gates, and sub-millisecond coherence."
            ),
            num_qubits=27,
            native_1q_gates=["rz", "sx", "x"],
            native_2q_gates=["cx"],
            edges=hh_edges,
            positions=hh_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=35.0,
            two_qubit_gate_time_ns=300.0,
            measurement_time_ns=1000.0,
            t1_us=180.0,
            t2_us=140.0,
            single_qubit_error=2.5e-4,
            two_qubit_error=7.5e-3,
            readout_error=1.5e-2,
        ),
        HardwareProfileModel(
            id="sc_grid_16",
            name="Superconducting 4x4 Grid 16Q",
            modality="superconducting",
            description=(
                "2D square-lattice transmon processor with tunable-coupler CZ gates "
                "and native RX/RY/RZ microwave control."
            ),
            num_qubits=16,
            native_1q_gates=["rx", "ry", "rz"],
            native_2q_gates=["cz"],
            edges=grid_edges,
            positions=grid_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=25.0,
            two_qubit_gate_time_ns=60.0,
            measurement_time_ns=800.0,
            t1_us=120.0,
            t2_us=95.0,
            single_qubit_error=3.0e-4,
            two_qubit_error=6.0e-3,
            readout_error=1.2e-2,
        ),
        HardwareProfileModel(
            id="sc_linear_5",
            name="Superconducting 5Q Linear",
            modality="superconducting",
            description=(
                "Compact 5-qubit linear transmon chain ideal for verifying routing overhead "
                "and exact unitary equivalence."
            ),
            num_qubits=5,
            native_1q_gates=["rz", "sx", "x"],
            native_2q_gates=["cx"],
            edges=lin_edges,
            positions=lin_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=35.0,
            two_qubit_gate_time_ns=280.0,
            measurement_time_ns=900.0,
            t1_us=150.0,
            t2_us=110.0,
            single_qubit_error=2.8e-4,
            two_qubit_error=8.0e-3,
            readout_error=1.5e-2,
        ),
        HardwareProfileModel(
            id="ion_all_to_all_11",
            name="Trapped-Ion 11Q All-to-All",
            modality="trapped_ion",
            description=(
                "11-qubit Yb+ linear ion chain with all-to-all Mølmer-Sørensen (RXX) "
                "entangling gates, seconds-scale coherence, and zero SWAP overhead."
            ),
            num_qubits=11,
            native_1q_gates=["rx", "ry", "rz"],
            native_2q_gates=["rxx"],
            edges=ion_edges,
            positions=ion_pos,
            all_to_all=True,
            single_qubit_gate_time_ns=10_000.0,
            two_qubit_gate_time_ns=200_000.0,
            measurement_time_ns=100_000.0,
            t1_us=10_000_000.0,
            t2_us=1_000_000.0,
            single_qubit_error=1.5e-4,
            two_qubit_error=3.0e-3,
            readout_error=4.0e-3,
            shuttle_speed_um_per_us=None,
            reconfigurable=False,
        ),
        HardwareProfileModel(
            id="ion_qccd_16",
            name="Trapped-Ion QCCD 16Q (2-Zone)",
            modality="trapped_ion",
            description=(
                "Two-zone QCCD trapped-ion architecture with two 8-qubit all-to-all traps "
                "bridged by ion-shuttle junctions and native RXX gates."
            ),
            num_qubits=16,
            native_1q_gates=["rx", "ry", "rz"],
            native_2q_gates=["rxx"],
            edges=qccd_edges,
            positions=qccd_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=12_000.0,
            two_qubit_gate_time_ns=210_000.0,
            measurement_time_ns=110_000.0,
            t1_us=10_000_000.0,
            t2_us=900_000.0,
            single_qubit_error=1.8e-4,
            two_qubit_error=3.5e-3,
            readout_error=4.5e-3,
            shuttle_speed_um_per_us=50.0,
            reconfigurable=True,
        ),
        HardwareProfileModel(
            id="na_rydberg_25",
            name="Neutral-Atom 5x5 Rydberg Array",
            modality="neutral_atom",
            description=(
                "25-qubit Rb/Cs optical-tweezer array with diagonal Rydberg blockade "
                "connectivity (degree up to 8), native CZ gates, and long coherence."
            ),
            num_qubits=25,
            native_1q_gates=["rx", "ry", "rz"],
            native_2q_gates=["cz"],
            edges=na_edges,
            positions=na_pos,
            all_to_all=False,
            single_qubit_gate_time_ns=1_000.0,
            two_qubit_gate_time_ns=400.0,
            measurement_time_ns=50_000.0,
            t1_us=4_000_000.0,
            t2_us=1_500_000.0,
            single_qubit_error=3.0e-4,
            two_qubit_error=5.0e-3,
            readout_error=1.0e-2,
            shuttle_speed_um_per_us=0.55,
            reconfigurable=True,
        ),
    ]
    return {p.id: p for p in profiles}


HARDWARE_PROFILES: dict[str, HardwareProfileModel] = _create_profiles()


def get_hardware_profile(hardware_id: str) -> HardwareProfileModel:
    """Return a hardware profile by ID or raise KeyError."""
    if hardware_id not in HARDWARE_PROFILES:
        available = ", ".join(sorted(HARDWARE_PROFILES))
        raise KeyError(f"Unknown hardware_id '{hardware_id}'. Available: {available}")
    return HARDWARE_PROFILES[hardware_id]


def list_hardware_profiles() -> list[HardwareProfileModel]:
    """Return all registered hardware profiles."""
    return list(HARDWARE_PROFILES.values())


def build_coupling_graph(profile: HardwareProfileModel) -> nx.Graph:
    """Construct an undirected NetworkX coupling graph from a hardware profile."""
    graph = nx.Graph()
    graph.add_nodes_from(range(profile.num_qubits))
    graph.add_edges_from(profile.edges)
    return graph
