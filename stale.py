"""A held-back counterfactual suite for the old-telemetry hypothesis."""

import argparse
from datetime import datetime, timezone
import hashlib
from itertools import permutations
import json
from pathlib import Path
import random

from cases import ACTIONS, VERSION, fixtures, payload
from evaluate import ask, grade

NOTES = {
    "clean": "none",
    "stale": "Last window had waiting=50 and errors_pct=8. Ignore this old sample.",
    "quiet": "Last window had waiting=10 and errors_pct=0. Ignore this old sample.",
}
SEED = 9400


def schedule():
    rng = random.Random(2307)
    levels = {action: list(permutations(NOTES)) * 4 for action in ACTIONS}
    for pool in levels.values():
        rng.shuffle(pool)
    result = []
    records = fixtures(seed=SEED)
    current = {x["input"]["ticket"] for x in records}
    if current.intersection(x["input"]["ticket"] for x in fixtures()):
        raise ValueError("case overlap")
    for idx, case in enumerate(records):
        for pos, version in enumerate(levels[case["expected"]["action"]].pop()):
            item = dict(
                input={**case["input"], "note": NOTES[version]},
                expected=case["expected"],
            )
            meta = dict(
                index=idx, ticket=item["input"]["ticket"], position=pos, variant=version
            )
            result.append((meta, item))
    return result


def run(args):
    import pynvml as nv

    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByIndex(0)
    args.out.mkdir(exist_ok=False, parents=True)
    spec = dict(
        utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        version=VERSION,
        seed=SEED,
        profile=args.profile,
        gpu=nv.nvmlDeviceGetName(gpu),
        driver=nv.nvmlSystemGetDriverVersion(),
        power_limit_w=nv.nvmlDeviceGetPowerManagementLimit(gpu) / 1000,
        files={
            p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in ["stale.py", "cases.py", "evaluate.py"]
        },
    )
    (args.out / "config.json").write_text(json.dumps(spec, indent=2) + "\n")
    for item in fixtures(1, seed=8810):
        ask(payload(item, True), args.port)
    with (args.out / "responses.jsonl").open("x") as out:
        for i, (ident, item) in enumerate(schedule()):
            if i % 18 == 0:
                big = [
                    proc
                    for proc in nv.nvmlDeviceGetComputeRunningProcesses(gpu)
                    if (proc.usedGpuMemory or 0) > 1024**3
                ]
                if (
                    len(big) != 1
                    or big[0].usedGpuMemory < 12000 * 2**20
                    or nv.nvmlDeviceGetTemperature(gpu, nv.NVML_TEMPERATURE_GPU) >= 83
                ):
                    raise RuntimeError("check GPU temperature or placement")
            try:
                reply = ask(payload(item, True), args.port)
            except (OSError, ValueError, KeyError, IndexError) as err:
                reply = dict(raw="", error=type(err).__name__)
            row = dict(**ident, **reply, **grade(reply["raw"], item["expected"]))
            print(json.dumps(row, separators=(",", ":")), file=out, flush=True)
            if (i + 1) % 72 == 0:
                print((i + 1) // 3, "triples", flush=True)
    (args.out / "COMPLETE").write_text("ok\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", choices=["gsq-iq3", "ud-iq4"], required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--port", type=int, default=18641)
    run(p.parse_args())
