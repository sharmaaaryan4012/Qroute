"""OpenQASM 2.0 parser and exporter using qiskit.qasm2.loads and qiskit.qasm2.dumps ONLY."""

from __future__ import annotations

from qiskit import QuantumCircuit
from qiskit.qasm2 import LEGACY_CUSTOM_INSTRUCTIONS, QASM2ParseError, dumps, loads

from app.ir import QuantumCircuitIR

# Gates natively handled by QRoute IR/decomposer without unrolling custom definitions
KNOWN_PRIMITIVE_GATES = {
    "id",
    "x",
    "y",
    "z",
    "h",
    "s",
    "sdg",
    "t",
    "tdg",
    "sx",
    "sxdg",
    "rx",
    "ry",
    "rz",
    "p",
    "u1",
    "u2",
    "u3",
    "u",
    "cx",
    "cz",
    "cy",
    "ch",
    "swap",
    "iswap",
    "rxx",
    "ryy",
    "rzz",
    "cp",
    "cu1",
    "crx",
    "cry",
    "crz",
    "ccx",
    "cswap",
    "measure",
    "barrier",
    "reset",
}

# Standard OpenQASM 2.0 gate definitions for gates outside strict qelib1.inc
_QASM2_EXTRA_GATE_DEFS: dict[str, str] = {
    "sx": "gate sx a { rx(pi/2) a; }",
    "sxdg": "gate sxdg a { rx(-pi/2) a; }",
    "swap": "gate swap a,b { cx a,b; cx b,a; cx a,b; }",
    "iswap": "gate iswap a,b { s a; s b; h a; cx a,b; cx b,a; h b; }",
    "rxx": "gate rxx(theta) a,b { h a; h b; cx a,b; rz(theta) b; cx a,b; h a; h b; }",
    "ryy": "gate ryy(theta) a,b { rx(pi/2) a; rx(pi/2) b; cx a,b; rz(theta) b; cx a,b; rx(-pi/2) a; rx(-pi/2) b; }",
    "rzz": "gate rzz(theta) a,b { cx a,b; rz(theta) b; cx a,b; }",
    "cswap": "gate cswap a,b,c { cx c,b; ccx a,b,c; cx c,b; }",
}


def parse_qasm_to_qiskit(qasm_str: str) -> QuantumCircuit:
    """Parse an OpenQASM 2.0 string into a Qiskit QuantumCircuit without transpiling."""
    try:
        return loads(qasm_str)
    except QASM2ParseError:
        return loads(qasm_str, custom_instructions=LEGACY_CUSTOM_INSTRUCTIONS)


def _append_qiskit_inst(
    ir: QuantumCircuitIR,
    inst_op,
    qubit_indices: tuple[int, ...],
    clbit_indices: tuple[int, ...],
) -> None:
    """Recursively append a Qiskit CircuitInstruction into QuantumCircuitIR."""
    name = inst_op.name.lower()
    if name == "u":
        name = "u3"
    elif name == "p":
        name = "u1"

    if name in KNOWN_PRIMITIVE_GATES:
        params = tuple(float(p) for p in inst_op.params)
        ir.add_op(
            name=name,
            qubits=qubit_indices,
            params=params,
            clbits=clbit_indices,
            is_swap=(name == "swap"),
        )
        return

    definition = getattr(inst_op, "definition", None)
    if definition is None:
        raise ValueError(f"Unsupported gate '{inst_op.name}' with no decomposition definition")

    for sub_inst in definition.data:
        sub_qubits = tuple(
            qubit_indices[definition.find_bit(q).index] for q in sub_inst.qubits
        )
        sub_clbits = tuple(
            clbit_indices[definition.find_bit(c).index] for c in sub_inst.clbits
        )
        _append_qiskit_inst(ir, sub_inst.operation, sub_qubits, sub_clbits)


def qasm_to_ir(qasm_str: str) -> QuantumCircuitIR:
    """Convert an OpenQASM 2.0 string to QuantumCircuitIR."""
    qc = parse_qasm_to_qiskit(qasm_str)
    ir = QuantumCircuitIR(num_qubits=qc.num_qubits, num_clbits=qc.num_clbits)
    for inst in qc.data:
        q_indices = tuple(qc.find_bit(q).index for q in inst.qubits)
        c_indices = tuple(qc.find_bit(c).index for c in inst.clbits)
        _append_qiskit_inst(ir, inst.operation, q_indices, c_indices)
    return ir


def ir_to_qasm(ir: QuantumCircuitIR) -> str:
    """Export QuantumCircuitIR to a self-contained OpenQASM 2.0 string via qiskit.qasm2.dumps."""
    qc = QuantumCircuit(ir.num_qubits, ir.num_clbits) if ir.num_clbits > 0 else QuantumCircuit(ir.num_qubits)
    used_extras: set[str] = set()

    for op in ir.ops:
        name = op.name
        qargs = list(op.qubits)
        cargs = list(op.clbits)
        params = list(op.params)

        if name in _QASM2_EXTRA_GATE_DEFS:
            used_extras.add(name)

        if name == "id":
            qc.id(qargs[0])
        elif name == "x":
            qc.x(qargs[0])
        elif name == "y":
            qc.y(qargs[0])
        elif name == "z":
            qc.z(qargs[0])
        elif name == "h":
            qc.h(qargs[0])
        elif name == "s":
            qc.s(qargs[0])
        elif name == "sdg":
            qc.sdg(qargs[0])
        elif name == "t":
            qc.t(qargs[0])
        elif name == "tdg":
            qc.tdg(qargs[0])
        elif name == "sx":
            qc.sx(qargs[0])
        elif name == "sxdg":
            qc.sxdg(qargs[0])
        elif name == "rx":
            qc.rx(params[0], qargs[0])
        elif name == "ry":
            qc.ry(params[0], qargs[0])
        elif name == "rz":
            qc.rz(params[0], qargs[0])
        elif name in ("p", "u1"):
            qc.p(params[0], qargs[0])
        elif name == "u2":
            qc.u(3.141592653589793 / 2.0, params[0], params[1], qargs[0])
        elif name in ("u3", "u"):
            qc.u(params[0], params[1], params[2], qargs[0])
        elif name == "cx":
            qc.cx(qargs[0], qargs[1])
        elif name == "cz":
            qc.cz(qargs[0], qargs[1])
        elif name == "cy":
            qc.cy(qargs[0], qargs[1])
        elif name == "ch":
            qc.ch(qargs[0], qargs[1])
        elif name == "swap":
            qc.swap(qargs[0], qargs[1])
        elif name == "iswap":
            qc.iswap(qargs[0], qargs[1])
        elif name == "rxx":
            qc.rxx(params[0], qargs[0], qargs[1])
        elif name == "ryy":
            qc.ryy(params[0], qargs[0], qargs[1])
        elif name == "rzz":
            qc.rzz(params[0], qargs[0], qargs[1])
        elif name in ("cp", "cu1"):
            qc.cp(params[0], qargs[0], qargs[1])
        elif name == "crx":
            qc.crx(params[0], qargs[0], qargs[1])
        elif name == "cry":
            qc.cry(params[0], qargs[0], qargs[1])
        elif name == "crz":
            qc.crz(params[0], qargs[0], qargs[1])
        elif name == "ccx":
            qc.ccx(qargs[0], qargs[1], qargs[2])
        elif name == "cswap":
            qc.cswap(qargs[0], qargs[1], qargs[2])
        elif name == "barrier":
            qc.barrier(qargs)
        elif name == "reset":
            qc.reset(qargs[0])
        elif name == "measure":
            qc.measure(qargs[0], cargs[0])
        else:
            raise ValueError(f"Cannot export unsupported IR operation '{name}' to OpenQASM 2.0")

    raw_qasm = dumps(qc)

    # Ensure emitted QASM is self-contained for strict qiskit.qasm2.loads()
    if not used_extras:
        return raw_qasm

    lines = raw_qasm.splitlines()
    out_lines: list[str] = []
    inserted = False
    for line in lines:
        out_lines.append(line)
        if not inserted and line.strip().startswith('include "qelib1.inc";'):
            for gate_name in sorted(used_extras):
                out_lines.append(_QASM2_EXTRA_GATE_DEFS[gate_name])
            inserted = True
    return "\n".join(out_lines) + "\n"
