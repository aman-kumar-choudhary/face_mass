#!/usr/bin/env python3
"""
FAISS IndexFlatIP benchmark.

Tests:
    1. Sequential search
    2. Batched search
    3. Concurrent CPU search
    4. Batched GPU search

Index:
    IndexFlatIP only

Vectors:
    L2-normalized float32 vectors

Therefore:
    Inner Product == Cosine Similarity

Example:

python scripts/benchmark_faiss.py \
    --sizes 10000,25000,50000,100000,250000,500000,1000000 \
    --queries 300 \
    --batch-sizes 1,5,10,20,50 \
    --workers 8
"""

import argparse
import csv
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import faiss
import numpy as np
import psutil


# ============================================================
# Utilities
# ============================================================

def percentile(values, p):
    if not values:
        return None

    return float(np.percentile(values, p))


def gpu_memory():
    """Return GPU memory used in MB."""
    try:
        output = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=2,
        )

        return float(output.splitlines()[0])

    except Exception:
        return None


# ============================================================
# Create IndexFlatIP
# ============================================================

def create_cpu_index(dim):
    """
    Exact cosine similarity search when vectors are normalized.
    """

    return faiss.IndexFlatIP(dim)


def create_gpu_index(dim):
    """
    Create a GPU IndexFlatIP.

    Returns:
        index
        StandardGpuResources
    """

    resources = faiss.StandardGpuResources()

    cpu_index = faiss.IndexFlatIP(dim)

    gpu_index = faiss.index_cpu_to_gpu(
        resources,
        0,
        cpu_index,
    )

    return gpu_index, resources


# ============================================================
# Add vectors
# ============================================================

def build_index(index, corpus):

    started = time.perf_counter()

    index.add(corpus)

    return (
        time.perf_counter() - started
    ) * 1000


# ============================================================
# Warmup
# ============================================================

def warmup(index, queries, k):

    warmup_count = min(
        20,
        len(queries),
    )

    index.search(
        queries[:warmup_count],
        k,
    )


# ============================================================
# Sequential benchmark
# ============================================================

def benchmark_sequential(
    index,
    queries,
    k,
):
    """
    One query at a time.

    Q1 -> FAISS
    Q2 -> FAISS
    Q3 -> FAISS
    ...
    """

    latencies = []

    total_start = time.perf_counter()

    for query in queries:

        start = time.perf_counter()

        index.search(
            query.reshape(1, -1),
            k,
        )

        latency = (
            time.perf_counter() - start
        ) * 1000

        latencies.append(latency)

    total_ms = (
        time.perf_counter() - total_start
    ) * 1000

    return {
        "total_search_ms": total_ms,

        "avg_query_ms": float(
            np.mean(latencies)
        ),

        "p50_ms": percentile(
            latencies,
            50,
        ),

        "p95_ms": percentile(
            latencies,
            95,
        ),

        "p99_ms": percentile(
            latencies,
            99,
        ),

        "qps": len(queries) / (
            total_ms / 1000
        ),
    }


# ============================================================
# Batched benchmark
# ============================================================

def benchmark_batch(
    index,
    queries,
    k,
    batch_size,
):
    """
    Search multiple queries together.

    Example batch_size=10:

        Q1  \
        Q2   \
        Q3    \
        ...    -> FAISS
        Q10  /
    """

    total_start = time.perf_counter()

    total_queries = 0

    for start in range(
        0,
        len(queries),
        batch_size,
    ):

        batch = queries[
            start:start + batch_size
        ]

        index.search(
            batch,
            k,
        )

        total_queries += len(batch)

    total_ms = (
        time.perf_counter() - total_start
    ) * 1000

    return {
        "total_search_ms": total_ms,

        "avg_query_ms": (
            total_ms / total_queries
        ),

        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,

        "qps": total_queries / (
            total_ms / 1000
        ),
    }


# ============================================================
# Safe concurrent CPU benchmark
# ============================================================

def benchmark_concurrent_cpu(
    index,
    queries,
    k,
    workers,
):
    """
    Concurrent CPU searches.

    This is safe to benchmark with
    a controlled number of workers.

    DO NOT use hundreds of threads
    against one GPU FAISS index.
    """

    def search_one(query):

        start = time.perf_counter()

        index.search(
            query.reshape(1, -1),
            k,
        )

        return (
            time.perf_counter() - start
        ) * 1000

    total_start = time.perf_counter()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        latencies = list(
            executor.map(
                search_one,
                queries,
            )
        )

    total_ms = (
        time.perf_counter() - total_start
    ) * 1000

    return {
        "total_search_ms": total_ms,

        "avg_query_ms": float(
            np.mean(latencies)
        ),

        "p50_ms": percentile(
            latencies,
            50,
        ),

        "p95_ms": percentile(
            latencies,
            95,
        ),

        "p99_ms": percentile(
            latencies,
            99,
        ),

        "qps": len(queries) / (
            total_ms / 1000
        ),
    }


# ============================================================
# Benchmark one index
# ============================================================

def benchmark_index(
    index,
    corpus,
    queries,
    device,
    batch_sizes,
    workers,
    k=5,
):
    """
    Run all benchmark modes.
    """

    process = psutil.Process()

    before_ram = process.memory_info().rss
    before_gpu = gpu_memory()

    # --------------------------------------------------------
    # Build
    # --------------------------------------------------------

    build_ms = build_index(
        index,
        corpus,
    )

    # --------------------------------------------------------
    # Warmup
    # --------------------------------------------------------

    warmup(
        index,
        queries,
        k,
    )

    results = []

    # --------------------------------------------------------
    # Sequential
    # --------------------------------------------------------

    result = benchmark_sequential(
        index,
        queries,
        k,
    )

    results.append(
        make_result(
            "sequential",
            device,
            corpus,
            queries,
            build_ms,
            result,
            process,
            before_ram,
            before_gpu,
            k,
            workers,
        )
    )

    # --------------------------------------------------------
    # Batched
    # --------------------------------------------------------

    for batch_size in batch_sizes:

        result = benchmark_batch(
            index,
            queries,
            k,
            batch_size,
        )

        results.append(
            make_result(
                f"batch_{batch_size}",
                device,
                corpus,
                queries,
                build_ms,
                result,
                process,
                before_ram,
                before_gpu,
                k,
                workers,
                batch_size=batch_size,
            )
        )

    # --------------------------------------------------------
    # Concurrent CPU only
    # --------------------------------------------------------

    if device == "cpu":

        result = benchmark_concurrent_cpu(
            index,
            queries,
            k,
            workers,
        )

        results.append(
            make_result(
                "concurrent_cpu",
                device,
                corpus,
                queries,
                build_ms,
                result,
                process,
                before_ram,
                before_gpu,
                k,
                workers,
            )
        )

    return results


# ============================================================
# Result formatter
# ============================================================

def make_result(
    mode,
    device,
    corpus,
    queries,
    build_ms,
    result,
    process,
    before_ram,
    before_gpu,
    k,
    workers,
    batch_size=None,
):
    after_gpu = gpu_memory()

    ram_delta = (
        process.memory_info().rss
        - before_ram
    ) / 1048576

    if (
        before_gpu is not None
        and after_gpu is not None
    ):
        vram_delta = (
            after_gpu - before_gpu
        )
    else:
        vram_delta = None

    return {
        "index": "IndexFlatIP",
        "device": device,
        "mode": mode,

        "vectors": len(corpus),
        "queries": len(queries),
        "dimension": corpus.shape[1],

        "build_ms": round(
            build_ms,
            2,
        ),

        "ram_delta_mb": round(
            ram_delta,
            2,
        ),

        "vram_delta_mb": (
            None
            if vram_delta is None
            else round(
                vram_delta,
                2,
            )
        ),

        "total_search_ms": round(
            result["total_search_ms"],
            4,
        ),

        "avg_query_ms": round(
            result["avg_query_ms"],
            4,
        ),

        "p50_ms": (
            None
            if result["p50_ms"] is None
            else round(
                result["p50_ms"],
                4,
            )
        ),

        "p95_ms": (
            None
            if result["p95_ms"] is None
            else round(
                result["p95_ms"],
                4,
            )
        ),

        "p99_ms": (
            None
            if result["p99_ms"] is None
            else round(
                result["p99_ms"],
                4,
            )
        ),

        "qps": round(
            result["qps"],
            2,
        ),

        "batch_size": batch_size,

        "workers": workers,

        "top_k": k,
    }


# ============================================================
# Main
# ============================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--sizes",
        default=(
            "10000,25000,50000,100000,"
            "250000,500000,1000000"
        ),
    )

    parser.add_argument(
        "--queries",
        type=int,
        default=300,
    )

    parser.add_argument(
        "--dim",
        type=int,
        default=512,
    )

    parser.add_argument(
        "--batch-sizes",
        default="1,5,10,20,50",
        help=(
            "Batch sizes for batched GPU/CPU "
            "search"
        ),
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help=(
            "CPU concurrent worker count. "
            "Not used for GPU concurrency."
        ),
    )

    parser.add_argument(
        "--output",
        default="./data/benchmarks",
    )

    args = parser.parse_args()

    batch_sizes = [
        int(x)
        for x in args.batch_sizes.split(",")
    ]

    rng = np.random.default_rng(42)

    results = []

    # --------------------------------------------------------
    # GPU availability
    # --------------------------------------------------------

    try:
        has_gpu = (
            faiss.get_num_gpus() > 0
        )
    except Exception:
        has_gpu = False

    print()
    print("=" * 50)
    print("FAISS IndexFlatIP Benchmark")
    print("=" * 50)

    print(
        f"GPU available : {has_gpu}"
    )

    print(
        f"Dimension     : {args.dim}"
    )

    print(
        f"Queries       : {args.queries}"
    )

    print(
        f"Batch sizes   : {batch_sizes}"
    )

    print(
        f"CPU workers   : {args.workers}"
    )

    print()

    # --------------------------------------------------------
    # Test every index size
    # --------------------------------------------------------

    for size in map(
        int,
        args.sizes.split(","),
    ):

        print(
            f"Benchmarking {size:,} vectors..."
        )

        # ----------------------------------------------------
        # Database vectors
        # ----------------------------------------------------

        corpus = rng.standard_normal(
            (
                size,
                args.dim,
            ),
            dtype=np.float32,
        )

        faiss.normalize_L2(
            corpus
        )

        # ----------------------------------------------------
        # Query vectors
        # ----------------------------------------------------

        queries = rng.standard_normal(
            (
                args.queries,
                args.dim,
            ),
            dtype=np.float32,
        )

        faiss.normalize_L2(
            queries
        )

        # ----------------------------------------------------
        # CPU
        # ----------------------------------------------------

        cpu_index = create_cpu_index(
            args.dim
        )

        cpu_results = benchmark_index(
            cpu_index,
            corpus,
            queries,
            "cpu",
            batch_sizes,
            args.workers,
        )

        results.extend(
            cpu_results
        )

        # ----------------------------------------------------
        # GPU
        # ----------------------------------------------------

        if has_gpu:

            gpu_index, gpu_resources = (
                create_gpu_index(
                    args.dim
                )
            )

            gpu_results = benchmark_index(
                gpu_index,
                corpus,
                queries,
                "gpu",
                batch_sizes,
                args.workers,
            )

            results.extend(
                gpu_results
            )

            # Explicitly release GPU objects
            del gpu_index
            del gpu_resources

    # ========================================================
    # Save results
    # ========================================================

    output = Path(
        args.output
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = time.strftime(
        "%Y%m%d-%H%M%S"
    )

    json_path = (
        output
        / f"faiss-flatip-{timestamp}.json"
    )

    csv_path = (
        output
        / f"faiss-flatip-{timestamp}.csv"
    )

    json_path.write_text(
        json.dumps(
            results,
            indent=2,
        )
    )

    with csv_path.open(
        "w",
        newline="",
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=results[0].keys(),
        )

        writer.writeheader()

        writer.writerows(
            results
        )

    print()
    print("=" * 50)
    print("Benchmark completed")
    print("=" * 50)

    print(
        json.dumps(
            {
                "json": str(
                    json_path
                ),
                "csv": str(
                    csv_path
                ),
                "rows": len(results),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()