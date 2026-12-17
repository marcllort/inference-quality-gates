"""Look for serving-induced drift by replaying the same 144 decisions under load."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import time

from cases import VERSION, fixtures, payload
from evaluate import ask, grade

SCHEDULE = ((1, 4), (4, 1))


def run(args):
    import pynvml as nv

    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByIndex(0)
    args.out.mkdir(exist_ok=False, parents=True)
    cases = fixtures()
    manifest = dict(
        utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        version=VERSION,
        profile="gsq-iq3",
        mode="schema",
        layout=args.layout,
        schedule=SCHEDULE,
        gpu=nv.nvmlDeviceGetName(gpu),
        driver=nv.nvmlSystemGetDriverVersion(),
        power_limit_w=nv.nvmlDeviceGetPowerManagementLimit(gpu) / 1000,
        files={
            p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in ["evaluate.py", "cases.py", "load_eval.py"]
        },
    )
    (args.out / "config.json").write_text(json.dumps(manifest, indent=2) + "\n")

    def send(i):
        case = cases[i]
        t0 = time.perf_counter_ns()
        try:
            res = ask(payload(case, True), args.port)
        except (OSError, ValueError, KeyError, IndexError) as err:
            res = dict(raw="", error=type(err).__name__)
        done = time.perf_counter_ns()
        return dict(
            index=i,
            ticket=case["input"]["ticket"],
            start_ms=round((t0 - start) / 1e6, 3),
            done_ms=round((done - start) / 1e6, 3),
            **res,
            **grade(res["raw"], case["expected"]),
        )

    warm = [payload(r, True) for r in fixtures(2, seed=8810)][:8]
    with (args.out / "responses.jsonl").open("x") as f:
        for block, levels in enumerate(SCHEDULE):
            order = list(range(len(cases)))
            random.Random(3890 + block).shuffle(order)
            for level in levels:
                with ThreadPoolExecutor(max_workers=level) as pool:
                    list(pool.map(lambda row: ask(row, args.port), warm))
                    start = time.perf_counter_ns()
                    for rank, row in enumerate(pool.map(send, order)):
                        if rank % 12 == 0:
                            devices = [
                                p
                                for p in nv.nvmlDeviceGetComputeRunningProcesses(gpu)
                                if (p.usedGpuMemory or 0) > 1024**3
                            ]
                            if (
                                len(devices) != 1
                                or devices[0].usedGpuMemory < 12000 * 2**20
                            ):
                                raise RuntimeError("check CUDA placement")
                            if (
                                nv.nvmlDeviceGetTemperature(
                                    gpu, nv.NVML_TEMPERATURE_GPU
                                )
                                >= 83
                            ):
                                raise RuntimeError("GPU temperature limit reached")
                        print(
                            json.dumps(
                                dict(block=block, clients=level, rank=rank, **row),
                                separators=(",", ":"),
                            ),
                            file=f,
                            flush=True,
                        )
                print(
                    "block",
                    block,
                    "clients",
                    level,
                    "elapsed",
                    round((time.perf_counter_ns() - start) / 1e9, 2),
                    flush=True,
                )
    (args.out / "COMPLETE").write_text("ok\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--layout", choices=["separate", "unified"], required=True)
    p.add_argument("--port", type=int, default=18641)
    run(p.parse_args())
