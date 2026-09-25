import json
import resource
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

def peak_rss_mb() -> float:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(rss / 2**20 if sys.platform == "darwin" else rss / 2**10, 1)

def accelerator_mb(device: str) -> float | None:
    import torch

    if device.startswith("mps"):
        return round(torch.mps.driver_allocated_memory() / 2**20, 1)
    if device.startswith("cuda"):
        return round(torch.cuda.max_memory_allocated() / 2**20, 1)
    return None

class Telemetry:
    """A Laya hook that records on-device latency and token counts for every prediction."""

    def __init__(self):
        self.calls: list[dict] = []
        self.load_ms: dict[str, float] = {}

    def on_predict_end(self, ctx) -> None:
        self.calls.append({
            "model": ctx.model,
            "device": str(ctx.agent.device),
            "elapsed_ms": round(ctx.elapsed_ms, 2),
            "input_tokens": (ctx.usage or {}).get("input_tokens"),
            "error": repr(ctx.error) if ctx.error else None,
        })

    def timed_load(self, model: str, load: Callable[[str], object]) -> None:
        if model not in self.load_ms:
            started = time.perf_counter()
            load(model)
            self.load_ms[model] = round((time.perf_counter() - started) * 1000, 1)

    def summary(self, calls: list[dict] | None = None) -> dict:
        calls = self.calls if calls is None else calls
        latencies = sorted(c["elapsed_ms"] for c in calls)
        tokens = [c["input_tokens"] for c in calls if c["input_tokens"] is not None]
        device = calls[-1]["device"] if calls else None
        return {
            "calls": len(calls),
            "device": device,
            "p50_ms": round(statistics.median(latencies), 1) if latencies else None,
            "p95_ms": round(latencies[int(0.95 * (len(latencies) - 1))], 1) if latencies else None,
            "mean_input_tokens": round(statistics.mean(tokens), 1) if tokens else None,
            "errors": sum(1 for c in calls if c["error"]),
            "load_ms": dict(self.load_ms),
            "peak_rss_mb": peak_rss_mb(),
            "accelerator_mb": accelerator_mb(device) if device else None,
        }

    def append_summary(self, path: Path, **extra) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **extra, **self.summary()}) + "\n")
