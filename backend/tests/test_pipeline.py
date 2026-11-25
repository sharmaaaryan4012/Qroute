"""End-to-end tests for QRoute compiler pipeline, noise estimation, FastAPI endpoints, and no-transpile rule."""

from __future__ import annotations

import ast
from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from qiskit.qasm2 import loads

from app.benchmarks import BENCHMARKS, get_benchmark
from app.hardware_profiles import build_coupling_graph, get_hardware_profile
from app.main import app, compile_circuit
from app.models import CompileRequest
from tests.test_router import verify_logical_equivalence

client = TestClient(app)


def test_no_qiskit_transpile_used_anywhere_in_app() -> None:
    """Enforce strict engineering rule: zero qiskit.transpile or transpiler passes."""
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in app_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=py_file.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "transpil" not in alias.name.lower(), (
                        f"Forbidden import '{alias.name}' in {py_file.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                mod = (node.module or "").lower()
                assert "transpil" not in mod, f"Forbidden import from '{mod}' in {py_file.name}"
                for alias in node.names:
                    assert "transpil" not in alias.name.lower(), (
                        f"Forbidden imported symbol '{alias.name}' in {py_file.name}"
                    )
            elif isinstance(node, ast.Attribute):
                assert "transpil" not in node.attr.lower(), (
                    f"Forbidden attribute '{node.attr}' in {py_file.name}"
                )
            elif isinstance(node, ast.Name):
                assert "transpil" not in node.id.lower(), (
                    f"Forbidden identifier '{node.id}' in {py_file.name}"
                )


@pytest.mark.parametrize("benchmark_id", ["bell_2", "ghz_5", "grover_3", "adder_4", "qft_4", "qft_6", "vqe_6"])
@pytest.mark.parametrize("hw_id", ["sc_heavy_hex_27", "ion_all_to_all_11", "na_rydberg_25"])
def test_end_to_end_pipeline_benchmarks_across_modalities(benchmark_id: str, hw_id: str) -> None:
    bench = get_benchmark(benchmark_id)
    profile = get_hardware_profile(hw_id)

    res = compile_circuit(
        CompileRequest(
            qasm=bench.qasm,
            hardware_id=hw_id,
            routing_strategy="sabre",
            optimize=True,
            decompose=True,
            seed=42,
        )
    )

    # Strict native gate check
    allowed = set(profile.native_1q_gates) | set(profile.native_2q_gates)
    graph = build_coupling_graph(profile)
    for gate in res.compiled_gates:
        if gate.name in ("barrier", "measure", "reset"):
            continue
        assert gate.name in allowed, f"Non-native gate {gate.name} on {hw_id}"
        if len(gate.qubits) == 2 and not profile.all_to_all:
            assert graph.has_edge(gate.qubits[0], gate.qubits[1]), (
                f"Coupling violation {gate.qubits} on {hw_id}"
            )

    # Self-contained OpenQASM 2.0 parse check (no custom_instructions required)
    qc_in = loads(bench.qasm) if "swap" not in bench.qasm else None
    if qc_in is None:
        from app.parser import parse_qasm_to_qiskit
        qc_in = parse_qasm_to_qiskit(bench.qasm)
    qc_compiled = loads(res.compiled_qasm)

    verify_logical_equivalence(qc_in, qc_compiled, res.initial_mapping, res.final_mapping)

    # Noise & schedule sanity checks
    assert 0.0 < res.noise_estimate.estimated_fidelity <= 1.0
    assert res.noise_estimate.critical_path_ns >= 0.0
    assert res.noise_estimate.idle_time_total_ns >= 0.0
    if profile.all_to_all:
        assert res.inserted_swaps == 0


def test_cross_modality_physical_tradeoffs() -> None:
    """Verify superconducting vs trapped-ion vs neutral-atom tradeoffs on QFT-6."""
    qft6 = get_benchmark("qft_6")

    sc_res = compile_circuit(CompileRequest(qasm=qft6.qasm, hardware_id="sc_heavy_hex_27"))
    ion_res = compile_circuit(CompileRequest(qasm=qft6.qasm, hardware_id="ion_all_to_all_11"))
    na_res = compile_circuit(CompileRequest(qasm=qft6.qasm, hardware_id="na_rydberg_25"))

    # Trapped-ion needs zero routing SWAPs, whereas sparse heavy-hex needs SWAPs
    assert ion_res.inserted_swaps == 0
    assert sc_res.inserted_swaps > 0

    # Superconducting executes orders of magnitude faster in wall-clock ns than trapped-ion
    assert sc_res.noise_estimate.total_duration_ns < ion_res.noise_estimate.total_duration_ns
    assert na_res.noise_estimate.total_duration_ns < ion_res.noise_estimate.total_duration_ns


def test_fastapi_endpoints() -> None:
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_hw = client.get("/api/hardware")
    assert r_hw.status_code == 200
    hw_list = r_hw.json()
    assert len(hw_list) >= 5
    modalities = {h["modality"] for h in hw_list}
    assert modalities == {"superconducting", "trapped_ion", "neutral_atom"}

    r_bench = client.get("/api/benchmarks")
    assert r_bench.status_code == 200
    assert len(r_bench.json()) == len(BENCHMARKS)

    r_qft = client.get("/api/benchmarks/qft_4")
    assert r_qft.status_code == 200
    qasm = r_qft.json()["qasm"]

    r_compile = client.post(
        "/api/compile",
        json={"qasm": qasm, "hardware_id": "sc_grid_16", "routing_strategy": "sabre"},
    )
    assert r_compile.status_code == 200
    payload = r_compile.json()
    assert payload["hardware_id"] == "sc_grid_16"
    assert payload["compiled_stats"]["total_gates"] > 0
    assert len(payload["noise_estimate"]["schedule"]) > 0

    r_compare = client.post(
        "/api/compare",
        json={
            "qasm": qasm,
            "hardware_ids": ["sc_heavy_hex_27", "ion_all_to_all_11", "na_rydberg_25"],
            "routing_strategy": "sabre",
        },
    )
    assert r_compare.status_code == 200
    cmp_data = r_compare.json()
    assert len(cmp_data["results"]) == 3


def test_fastapi_error_handling() -> None:
    r_missing_hw = client.get("/api/hardware/nonexistent")
    assert r_missing_hw.status_code == 404

    r_bad_qasm = client.post(
        "/api/compile",
        json={"qasm": "NOT VALID QASM;", "hardware_id": "sc_linear_5"},
    )
    assert r_bad_qasm.status_code == 400
