"""Native gate decomposition and SU(2) Euler synthesis built from scratch with NumPy."""

from __future__ import annotations

import math
import numpy as np

from app.ir import GateNode, QuantumCircuitIR
from app.models import HardwareProfileModel

_EPS = 1e-9
_TWO_PI = 2.0 * math.pi


def normalize_angle(angle: float) -> float:
    """Wrap an angle into (-pi, pi]."""
    wrapped = (angle + math.pi) % _TWO_PI - math.pi
    if wrapped <= -math.pi + _EPS:
        return math.pi
    if abs(wrapped) < _EPS:
        return 0.0
    return float(wrapped)


def rz_matrix(theta: float) -> np.ndarray:
    half = 0.5 * theta
    return np.array(
        [[np.exp(-1j * half), 0.0], [0.0, np.exp(1j * half)]],
        dtype=np.complex128,
    )


def ry_matrix(theta: float) -> np.ndarray:
    half = 0.5 * theta
    c, s = math.cos(half), math.sin(half)
    return np.array([[c, -s], [s, c]], dtype=np.complex128)


def rx_matrix(theta: float) -> np.ndarray:
    half = 0.5 * theta
    c, s = math.cos(half), math.sin(half)
    return np.array([[c, -1j * s], [-1j * s, c]], dtype=np.complex128)


def u3_matrix(theta: float, phi: float, lam: float) -> np.ndarray:
    half = 0.5 * theta
    c, s = math.cos(half), math.sin(half)
    return np.array(
        [
            [c, -np.exp(1j * lam) * s],
            [np.exp(1j * phi) * s, np.exp(1j * (phi + lam)) * c],
        ],
        dtype=np.complex128,
    )


def single_qubit_matrix(name: str, params: tuple[float, ...] = ()) -> np.ndarray:
    """Return the exact 2x2 unitary matrix for any standard 1-qubit gate."""
    g = name.lower()
    if g == "id":
        return np.eye(2, dtype=np.complex128)
    if g == "x":
        return np.array([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128)
    if g == "y":
        return np.array([[0.0, -1j], [1j, 0.0]], dtype=np.complex128)
    if g == "z":
        return np.array([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128)
    if g == "h":
        inv_sqrt2 = 1.0 / math.sqrt(2.0)
        return inv_sqrt2 * np.array([[1.0, 1.0], [1.0, -1.0]], dtype=np.complex128)
    if g == "s":
        return np.array([[1.0, 0.0], [0.0, 1j]], dtype=np.complex128)
    if g == "sdg":
        return np.array([[1.0, 0.0], [0.0, -1j]], dtype=np.complex128)
    if g == "t":
        return np.array([[1.0, 0.0], [0.0, np.exp(1j * math.pi / 4.0)]], dtype=np.complex128)
    if g == "tdg":
        return np.array([[1.0, 0.0], [0.0, np.exp(-1j * math.pi / 4.0)]], dtype=np.complex128)
    if g == "sx":
        return 0.5 * np.array([[1.0 + 1j, 1.0 - 1j], [1.0 - 1j, 1.0 + 1j]], dtype=np.complex128)
    if g == "sxdg":
        return 0.5 * np.array([[1.0 - 1j, 1.0 + 1j], [1.0 + 1j, 1.0 - 1j]], dtype=np.complex128)
    if g == "rx":
        return rx_matrix(params[0])
    if g == "ry":
        return ry_matrix(params[0])
    if g == "rz":
        return rz_matrix(params[0])
    if g in ("p", "u1"):
        return np.array([[1.0, 0.0], [0.0, np.exp(1j * params[0])]], dtype=np.complex128)
    if g == "u2":
        return u3_matrix(math.pi / 2.0, params[0], params[1])
    if g in ("u3", "u"):
        return u3_matrix(params[0], params[1], params[2])
    raise ValueError(f"Unknown 1-qubit gate '{name}'")


def is_identity_1q(u_mat: np.ndarray, tol: float = 1e-8) -> bool:
    """Check whether a 2x2 unitary matrix is equivalent to I up to global phase."""
    det = np.linalg.det(u_mat)
    v = u_mat / np.sqrt(det)
    return abs(abs(np.trace(v)) - 2.0) < tol


def unitary_to_zyz(u_mat: np.ndarray) -> tuple[float, float, float]:
    """Factor a 2x2 unitary matrix into SU(2) ZYZ Euler angles (phi, theta, lam).

    Satisfies: U = e^{i*gamma} * Rz(phi) @ Ry(theta) @ Rz(lam).
    """
    det = np.linalg.det(u_mat)
    v = u_mat / np.sqrt(det)

    mag_00 = min(1.0, float(np.abs(v[0, 0])))
    mag_10 = min(1.0, float(np.abs(v[1, 0])))
    theta = 2.0 * math.atan2(mag_10, mag_00)

    if theta < 1e-10:
        phi = normalize_angle(2.0 * float(np.angle(v[1, 1])))
        return phi, 0.0, 0.0
    if math.pi - theta < 1e-10:
        phi = normalize_angle(2.0 * float(np.angle(v[1, 0])))
        return phi, math.pi, 0.0

    a = float(np.angle(v[1, 1]))
    b = float(np.angle(v[1, 0]))
    phi = normalize_angle(a + b)
    lam = normalize_angle(a - b)
    return phi, float(theta), lam


def synthesize_1q_native(
    u_mat: np.ndarray,
    native_1q_gates: list[str],
) -> list[tuple[str, tuple[float, ...]]]:
    """Synthesize a 2x2 unitary matrix strictly using the target hardware's native 1Q basis."""
    if is_identity_1q(u_mat):
        return []

    native_set = {g.lower() for g in native_1q_gates}
    phi, theta, lam = unitary_to_zyz(u_mat)

    if {"rx", "ry", "rz"}.issubset(native_set):
        # Check if pure RX rotation saves gates over ZYZ
        det = np.linalg.det(u_mat)
        v = u_mat / np.sqrt(det)
        if abs(v[0, 0].imag) < 1e-8 and abs(v[0, 1].real) < 1e-8 and abs(v[0, 0] - np.conj(v[1, 1])) < 1e-8:
            rx_angle = normalize_angle(2.0 * math.atan2(-v[0, 1].imag, v[0, 0].real))
            if abs(rx_angle) > _EPS:
                return [("rx", (rx_angle,))]

        ops: list[tuple[str, tuple[float, ...]]] = []
        if abs(lam) > _EPS:
            ops.append(("rz", (lam,)))
        if abs(theta) > _EPS:
            ops.append(("ry", (theta,)))
        if abs(phi) > _EPS:
            ops.append(("rz", (phi,)))
        return ops

    if {"rz", "sx", "x"}.issubset(native_set):
        ops = []
        if abs(theta) < 1e-9:
            total_z = normalize_angle(phi + lam)
            if abs(total_z) > _EPS:
                ops.append(("rz", (total_z,)))
            return ops

        if abs(theta - math.pi) < 1e-9:
            if abs(lam) > _EPS:
                ops.append(("rz", (lam,)))
            ops.append(("x", ()))
            phi_shifted = normalize_angle(phi + math.pi)
            if abs(phi_shifted) > _EPS:
                ops.append(("rz", (phi_shifted,)))
            return ops

        # Exact identity: Ry(theta) = e^{-i*pi/2} * Rz(pi) @ SX @ Rz(pi + theta) @ SX
        if abs(lam) > _EPS:
            ops.append(("rz", (lam,)))
        ops.append(("sx", ()))
        mid_z = normalize_angle(math.pi + theta)
        if abs(mid_z) > _EPS:
            ops.append(("rz", (mid_z,)))
        ops.append(("sx", ()))
        out_z = normalize_angle(phi + math.pi)
        if abs(out_z) > _EPS:
            ops.append(("rz", (out_z,)))
        return ops

    raise ValueError(f"Unsupported native 1-qubit gate basis: {native_1q_gates}")


def _unroll_ccx(a: int, b: int, c: int) -> list[tuple[str, tuple[int, ...], tuple[float, ...]]]:
    """Standard 6-CNOT exact Toffoli decomposition."""
    return [
        ("h", (c,), ()),
        ("cx", (b, c), ()),
        ("tdg", (c,), ()),
        ("cx", (a, c), ()),
        ("t", (c,), ()),
        ("cx", (b, c), ()),
        ("tdg", (c,), ()),
        ("cx", (a, c), ()),
        ("t", (b,), ()),
        ("t", (c,), ()),
        ("cx", (a, b), ()),
        ("h", (c,), ()),
        ("t", (a,), ()),
        ("tdg", (b,), ()),
        ("cx", (a, b), ()),
    ]


def unroll_multi_qubit_gates(ir: QuantumCircuitIR) -> QuantumCircuitIR:
    """Unroll >= 3-qubit gates (ccx, cswap) into 1Q and 2Q gates prior to routing."""
    out = ir.copy(empty=True)
    for op in ir.ops:
        if op.name == "ccx":
            a, b, c = op.qubits
            for g_name, g_qubits, g_params in _unroll_ccx(a, b, c):
                out.add_op(g_name, g_qubits, g_params)
        elif op.name == "cswap":
            a, b, c = op.qubits
            out.add_op("cx", (c, b))
            for g_name, g_qubits, g_params in _unroll_ccx(a, b, c):
                out.add_op(g_name, g_qubits, g_params)
            out.add_op("cx", (c, b))
        elif len(op.qubits) > 2 and op.is_unitary_gate:
            raise ValueError(f"Unsupported multi-qubit gate '{op.name}' with {len(op.qubits)} qubits")
        else:
            out.add_op(op.name, op.qubits, op.params, op.clbits, is_swap=op.is_swap)
    return out


def _2q_to_cx_basis(op: GateNode) -> list[tuple[str, tuple[int, ...], tuple[float, ...]]]:
    """Express any supported 2-qubit gate in terms of {1Q gates, cx}."""
    name = op.name
    q0, q1 = op.qubits
    params = op.params

    if name == "cx":
        return [("cx", (q0, q1), ())]
    if name == "cz":
        return [("h", (q1,), ()), ("cx", (q0, q1), ()), ("h", (q1,), ())]
    if name == "cy":
        return [("sdg", (q1,), ()), ("cx", (q0, q1), ()), ("s", (q1,), ())]
    if name == "ch":
        return [("ry", (q1,), (math.pi / 4.0,)), ("cx", (q0, q1), ()), ("ry", (q1,), (-math.pi / 4.0,))]
    if name == "swap":
        return [("cx", (q0, q1), ()), ("cx", (q1, q0), ()), ("cx", (q0, q1), ())]
    if name == "iswap":
        return [
            ("s", (q0,), ()),
            ("s", (q1,), ()),
            ("h", (q0,), ()),
            ("cx", (q0, q1), ()),
            ("cx", (q1, q0), ()),
            ("h", (q1,), ()),
        ]
    if name == "rzz":
        theta = params[0]
        return [("cx", (q0, q1), ()), ("rz", (q1,), (theta,)), ("cx", (q0, q1), ())]
    if name == "rxx":
        theta = params[0]
        return [
            ("h", (q0,), ()),
            ("h", (q1,), ()),
            ("cx", (q0, q1), ()),
            ("rz", (q1,), (theta,)),
            ("cx", (q0, q1), ()),
            ("h", (q0,), ()),
            ("h", (q1,), ()),
        ]
    if name == "ryy":
        theta = params[0]
        return [
            ("rx", (q0,), (math.pi / 2.0,)),
            ("rx", (q1,), (math.pi / 2.0,)),
            ("cx", (q0, q1), ()),
            ("rz", (q1,), (theta,)),
            ("cx", (q0, q1), ()),
            ("rx", (q0,), (-math.pi / 2.0,)),
            ("rx", (q1,), (-math.pi / 2.0,)),
        ]
    if name in ("cp", "cu1"):
        theta = params[0]
        return [
            ("rz", (q0,), (0.5 * theta,)),
            ("cx", (q0, q1), ()),
            ("rz", (q1,), (-0.5 * theta,)),
            ("cx", (q0, q1), ()),
            ("rz", (q1,), (0.5 * theta,)),
        ]
    if name == "crz":
        theta = params[0]
        return [
            ("rz", (q1,), (0.5 * theta,)),
            ("cx", (q0, q1), ()),
            ("rz", (q1,), (-0.5 * theta,)),
            ("cx", (q0, q1), ()),
        ]
    if name == "crx":
        theta = params[0]
        return [
            ("h", (q1,), ()),
            ("rz", (q1,), (0.5 * theta,)),
            ("cx", (q0, q1), ()),
            ("rz", (q1,), (-0.5 * theta,)),
            ("cx", (q0, q1), ()),
            ("h", (q1,), ()),
        ]
    if name == "cry":
        theta = params[0]
        return [
            ("ry", (q1,), (0.5 * theta,)),
            ("cx", (q0, q1), ()),
            ("ry", (q1,), (-0.5 * theta,)),
            ("cx", (q0, q1), ()),
        ]
    raise ValueError(f"Unsupported 2-qubit gate '{name}'")


def _cx_to_native_2q(
    c: int,
    t: int,
    native_2q_gates: list[str],
) -> list[tuple[str, tuple[int, ...], tuple[float, ...]]]:
    """Translate a CX(c, t) gate into the target hardware's native 2-qubit gate + 1Q rotations."""
    native = {g.lower() for g in native_2q_gates}
    if "cx" in native:
        return [("cx", (c, t), ())]
    if "cz" in native:
        return [("h", (t,), ()), ("cz", (c, t), ()), ("h", (t,), ())]
    if "rzz" in native:
        return [
            ("h", (t,), ()),
            ("rzz", (c, t), (math.pi / 2.0,)),
            ("rz", (c,), (-math.pi / 2.0,)),
            ("rz", (t,), (-math.pi / 2.0,)),
            ("h", (t,), ()),
        ]
    if "rxx" in native:
        return [
            ("ry", (c,), (math.pi / 2.0,)),
            ("rxx", (c, t), (math.pi / 2.0,)),
            ("rx", (c,), (-math.pi / 2.0,)),
            ("rx", (t,), (-math.pi / 2.0,)),
            ("ry", (c,), (-math.pi / 2.0,)),
        ]
    raise ValueError(f"Unsupported native 2-qubit gate basis: {native_2q_gates}")


def _decompose_2q_to_native(
    op: GateNode,
    native_2q_gates: list[str],
) -> list[tuple[str, tuple[int, ...], tuple[float, ...]]]:
    """Decompose any 2Q gate into target native 2Q gates + intermediate 1Q gates."""
    native = {g.lower() for g in native_2q_gates}
    if op.name == "cz" and "cz" in native:
        return [("cz", op.qubits, ())]
    if op.name == "cx" and "cx" in native:
        return [("cx", op.qubits, ())]
    if op.name == "rzz" and "rzz" in native:
        theta = op.params[0]
        if abs(theta % (4.0 * math.pi)) < _EPS:
            return []
        return [("rzz", op.qubits, (float(theta),))]
    if op.name == "rxx" and "rxx" in native:
        theta = op.params[0]
        if abs(theta % (4.0 * math.pi)) < _EPS:
            return []
        return [("rxx", op.qubits, (float(theta),))]

    cx_seq = _2q_to_cx_basis(op)
    out: list[tuple[str, tuple[int, ...], tuple[float, ...]]] = []
    for g_name, g_qubits, g_params in cx_seq:
        if g_name == "cx":
            out.extend(_cx_to_native_2q(g_qubits[0], g_qubits[1], native_2q_gates))
        else:
            out.append((g_name, g_qubits, g_params))
    return out


def decompose_circuit(
    ir: QuantumCircuitIR,
    profile: HardwareProfileModel,
) -> QuantumCircuitIR:
    """Decompose all gates in a routed QuantumCircuitIR into hardware-native 1Q and 2Q gates."""
    unrolled = unroll_multi_qubit_gates(ir)
    out = unrolled.copy(empty=True)

    # Accumulate pending 2x2 unitaries per qubit to fuse adjacent 1Q gates before synthesis
    pending_1q: dict[int, np.ndarray | None] = {q: None for q in range(unrolled.num_qubits)}

    def flush_qubit(q: int) -> None:
        mat = pending_1q[q]
        if mat is not None:
            for g_name, g_params in synthesize_1q_native(mat, profile.native_1q_gates):
                out.add_op(g_name, (q,), g_params)
            pending_1q[q] = None

    def push_1q(q: int, g_name: str, g_params: tuple[float, ...]) -> None:
        mat = single_qubit_matrix(g_name, g_params)
        if pending_1q[q] is None:
            pending_1q[q] = mat
        else:
            pending_1q[q] = mat @ pending_1q[q]

    for op in unrolled.ops:
        if not op.is_unitary_gate:
            for q in op.qubits:
                flush_qubit(q)
            out.add_op(op.name, op.qubits, op.params, op.clbits, is_swap=op.is_swap)
            continue

        if len(op.qubits) == 1:
            push_1q(op.qubits[0], op.name, op.params)
            continue

        if len(op.qubits) == 2:
            native_seq = _decompose_2q_to_native(op, profile.native_2q_gates)
            for g_name, g_qubits, g_params in native_seq:
                if len(g_qubits) == 1:
                    push_1q(g_qubits[0], g_name, g_params)
                else:
                    for q in g_qubits:
                        flush_qubit(q)
                    out.add_op(g_name, g_qubits, g_params)
            continue

        raise ValueError(f"Unexpected {len(op.qubits)}-qubit gate '{op.name}' during decomposition")

    for q in range(unrolled.num_qubits):
        flush_qubit(q)

    return out
