"""FastAPI backend and end-to-end compilation pipeline for QRoute."""

from __future__ import annotations

import os
import time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from qiskit.qasm2 import QASM2ParseError

from app import __version__
from app.benchmarks import get_benchmark, list_benchmarks
from app.decomposer import decompose_circuit, unroll_multi_qubit_gates
from app.hardware_profiles import get_hardware_profile, list_hardware_profiles
from app.models import (
    BenchmarkCircuitResponse,
    BenchmarkInfo,
    CompareEntry,
    CompareRequest,
    CompareResponse,
    CompileRequest,
    CompileResponse,
    HardwareProfileModel,
)
from app.noise_model import estimate_noise_and_runtime
from app.optimizer import optimize_circuit
from app.parser import ir_to_qasm, qasm_to_ir
from app.router import route_circuit


def _normalize_strategy(strategy: str) -> str:
    return "sabre" if strategy == "lookahead" else strategy


def compile_circuit(request: CompileRequest) -> CompileResponse:
    """Run the full QRoute compiler pipeline from OpenQASM 2.0 to native hardware IR."""
    try:
        profile = get_hardware_profile(request.hardware_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    strategy = _normalize_strategy(request.routing_strategy)
    timings: dict[str, float] = {}

    t0 = time.perf_counter()
    try:
        input_ir = qasm_to_ir(request.qasm)
    except (QASM2ParseError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid OpenQASM 2.0 input: {exc}") from exc
    timings["parse"] = round((time.perf_counter() - t0) * 1000.0, 3)

    input_stats = input_ir.compute_stats()

    t0 = time.perf_counter()
    unrolled_ir = unroll_multi_qubit_gates(input_ir)
    timings["unroll"] = round((time.perf_counter() - t0) * 1000.0, 3)

    t0 = time.perf_counter()
    try:
        routing_res = route_circuit(
            unrolled_ir,
            profile,
            strategy=strategy,
            lookahead_depth=request.sabre_lookahead_depth,
            lookahead_weight=request.sabre_lookahead_weight,
            decay_delta=request.sabre_decay_delta,
            initial_mapping=request.initial_mapping,
            seed=request.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    timings["route"] = round((time.perf_counter() - t0) * 1000.0, 3)

    routed_ir = routing_res.routed_ir
    routed_stats = routed_ir.compute_stats()
    routed_qasm = ir_to_qasm(routed_ir)

    compiled_ir = routed_ir
    if request.decompose:
        t0 = time.perf_counter()
        compiled_ir = decompose_circuit(compiled_ir, profile)
        timings["decompose"] = round((time.perf_counter() - t0) * 1000.0, 3)
    else:
        timings["decompose"] = 0.0

    if request.optimize:
        t0 = time.perf_counter()
        compiled_ir = optimize_circuit(compiled_ir, profile)
        timings["optimize"] = round((time.perf_counter() - t0) * 1000.0, 3)
    else:
        timings["optimize"] = 0.0

    t0 = time.perf_counter()
    noise_estimate = estimate_noise_and_runtime(compiled_ir, profile, include_schedule=True)
    timings["noise_estimate"] = round((time.perf_counter() - t0) * 1000.0, 3)

    compiled_stats = compiled_ir.compute_stats()
    compiled_qasm = ir_to_qasm(compiled_ir)
    compiled_gates = [op.to_serialized() for op in compiled_ir.ops]

    return CompileResponse(
        hardware_id=profile.id,
        hardware_name=profile.name,
        modality=profile.modality,
        routing_strategy=request.routing_strategy,
        input_qasm=request.qasm,
        routed_qasm=routed_qasm,
        compiled_qasm=compiled_qasm,
        initial_mapping=routing_res.initial_mapping,
        final_mapping=routing_res.final_mapping,
        input_stats=input_stats,
        routed_stats=routed_stats,
        compiled_stats=compiled_stats,
        inserted_swaps=routing_res.swap_count,
        noise_estimate=noise_estimate,
        routing_trace=routing_res.routing_trace,
        compiled_gates=compiled_gates,
        pass_timings_ms=timings,
    )


app = FastAPI(
    title="QRoute Backend",
    description="Cross-modality quantum circuit compiler and noise-aware simulator.",
    version=__version__,
)

_DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "https://qroute.saaryan.com",
    "https://www.qroute.saaryan.com",
]
_raw_cors_origins = os.getenv("CORS_ORIGINS", "")
_cors_origins = (
    [origin.strip() for origin in _raw_cors_origins.split(",") if origin.strip()]
    if _raw_cors_origins.strip()
    else _DEFAULT_CORS_ORIGINS
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "version": __version__}


@app.get("/api/hardware", response_model=list[HardwareProfileModel])
@app.get("/hardware", response_model=list[HardwareProfileModel])
def get_all_hardware() -> list[HardwareProfileModel]:
    """List all supported quantum hardware profiles across modalities."""
    return list_hardware_profiles()


@app.get("/api/hardware/{hardware_id}", response_model=HardwareProfileModel)
@app.get("/hardware/{hardware_id}", response_model=HardwareProfileModel)
def get_single_hardware(hardware_id: str) -> HardwareProfileModel:
    """Get a single hardware profile by ID."""
    try:
        return get_hardware_profile(hardware_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/benchmarks", response_model=list[BenchmarkInfo])
@app.get("/benchmarks", response_model=list[BenchmarkInfo])
def get_all_benchmarks() -> list[BenchmarkInfo]:
    """List preset quantum benchmark circuits."""
    return list_benchmarks()


@app.get("/api/benchmarks/{benchmark_id}", response_model=BenchmarkCircuitResponse)
@app.get("/benchmarks/{benchmark_id}", response_model=BenchmarkCircuitResponse)
def get_single_benchmark(benchmark_id: str) -> BenchmarkCircuitResponse:
    """Get a preset benchmark circuit by ID."""
    try:
        return get_benchmark(benchmark_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/compile", response_model=CompileResponse)
@app.post("/compile", response_model=CompileResponse)
def compile_endpoint(request: CompileRequest) -> CompileResponse:
    """Compile an OpenQASM 2.0 circuit onto a target quantum hardware profile."""
    return compile_circuit(request)


@app.post("/api/compare", response_model=CompareResponse)
@app.post("/compare", response_model=CompareResponse)
def compare_endpoint(request: CompareRequest) -> CompareResponse:
    """Compile a circuit across multiple hardware profiles for cross-modality comparison."""
    try:
        input_ir = qasm_to_ir(request.qasm)
    except (QASM2ParseError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid OpenQASM 2.0 input: {exc}") from exc

    target_ids = request.hardware_ids or ["sc_16", "ion_16", "na_16"]
    results: list[CompareEntry] = []

    for hw_id in target_ids:
        profile = get_hardware_profile(hw_id)
        res = compile_circuit(
            CompileRequest(
                qasm=request.qasm,
                hardware_id=hw_id,
                routing_strategy=request.routing_strategy,
                optimize=request.optimize,
                decompose=True,
                seed=request.seed,
            )
        )
        edge_swaps: dict[str, int] = {}
        for step in res.routing_trace:
            if step.action == "swap" and len(step.physical_qubits) == 2:
                a, b = sorted(step.physical_qubits)
                key = f"{a}-{b}"
                edge_swaps[key] = edge_swaps.get(key, 0) + 1

        active_qubits = sorted(
            {q for g in res.compiled_gates if g.name != "barrier" for q in g.qubits}
            | set(res.initial_mapping.values())
            | set(res.final_mapping.values())
        )

        results.append(
            CompareEntry(
                hardware_id=res.hardware_id,
                hardware_name=res.hardware_name,
                modality=res.modality,
                routing_strategy=res.routing_strategy,
                native_2q_gates=profile.native_2q_gates,
                compiled_stats=res.compiled_stats,
                swap_count=res.inserted_swaps,
                active_qubits=active_qubits,
                edge_swap_counts=edge_swaps,
                noise_estimate=res.noise_estimate,
                compiled_qasm=res.compiled_qasm,
                pass_timings_ms=res.pass_timings_ms,
            )
        )

    return CompareResponse(
        input_stats=input_ir.compute_stats(),
        results=results,
    )
