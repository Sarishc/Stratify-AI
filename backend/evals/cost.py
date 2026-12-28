"""Measure the computing a document takes, one at a time.  python -m evals.cost

Reports processor seconds (all cores together), which is what a server is paid for, and the memory of one worker.
"""
import json
import resource
import statistics
import sys
import time

from app.extraction import engine
from evals import external
from evals.corpus import build


def measure(cases: list[tuple[bytes, str]]) -> dict:
    cpu, wall = [], []
    for data, mime in cases:
        used, start = time.process_time(), time.perf_counter()
        engine.run(data, mime)
        cpu.append(time.process_time() - used)
        wall.append(time.perf_counter() - start)
    return {"documents": len(cpu), "cpu_seconds": {"mean": round(statistics.mean(cpu), 2), "max": round(max(cpu), 2)},
            "wall_seconds_mean": round(statistics.mean(wall), 2)}


def main() -> None:
    ours = list(build("heldout", 3, 7))
    out = {"digital": measure([(d, m) for _, m, d, _, scanned in ours if not scanned][:20]),
           "our_scans": measure([(d, m) for _, m, d, _, scanned in ours if scanned][:8])}
    if (external.ROOT / "sroie").exists():
        real = [c for c in external.sroie() if c.split == "dev"][:8]
        out["photographed_receipts"] = measure([(external.load(c.load), "image/jpeg") for c in real])
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    out["peak_memory_mb"] = round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
