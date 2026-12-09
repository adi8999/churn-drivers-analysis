"""Single-command end-to-end pipeline runner for Churn Drivers Analysis."""

import importlib.util
import sys
import time
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def run_module_main(label: str, script_path: Path) -> float:
    """Import and run a pipeline script's main() function with timing."""
    print(f"\n{'=' * 72}\n[STEP] {label} ({script_path.relative_to(BASE_DIR)})\n{'=' * 72}")
    t0 = time.perf_counter()
    spec = importlib.util.spec_from_file_location(script_path.stem, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()
    elapsed = time.perf_counter() - t0
    print(f"[DONE] {label} completed in {elapsed:.2f}s")
    return elapsed


def run_test_suite() -> float:
    """Discover and execute all pipeline validation tests."""
    print(f"\n{'=' * 72}\n[STEP] Automated Data Quality & SQL/Model Test Suite\n{'=' * 72}")
    t0 = time.perf_counter()
    suite = unittest.defaultTestLoader.discover(str(BASE_DIR / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    elapsed = time.perf_counter() - t0
    print(f"[DONE] Test suite passed in {elapsed:.2f}s")
    return elapsed


def main() -> None:
    t_start = time.perf_counter()
    steps = [
        ("1/3 Audit & Clean Raw Dataset", BASE_DIR / "notebooks" / "01_clean_and_audit.py"),
        ("2/3 Statistical Tests, 5-Fold CV Benchmark & SQL Views", BASE_DIR / "notebooks" / "02_stats_and_risk.py"),
        ("3/3 Build Interactive Web Dashboard", BASE_DIR / "notebooks" / "03_build_dashboard.py"),
    ]
    for label, path in steps:
        run_module_main(label, path)

    run_test_suite()
    total_time = time.perf_counter() - t_start
    print(f"\n{'=' * 72}\nPipeline & verification succeeded end-to-end in {total_time:.2f}s\n{'=' * 72}")


if __name__ == "__main__":
    main()
