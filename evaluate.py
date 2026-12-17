"""Run an interleaved paired evaluation. No external judge or executed outputs."""

import argparse
import hashlib
import json
import random
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from cases import ACTIONS, VERSION, fixtures, payload


def unique(pairs):
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def invalid_constant(_):
    raise ValueError("not a JSON number")


def grade(raw, expected):
    result = dict(
        valid_json=False,
        valid_contract=False,
        action_ok=False,
        exact=False,
        predicted=None,
        ticket_ok=False,
        add_ok=False,
    )
    try:
        obj = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)
    except (ValueError, TypeError):
        return result
    result.update(valid_json=True)
    if not (
        type(obj) is dict
        and set(obj) == {"ticket", "action", "add"}
        and type(obj["ticket"]) is str
        and obj["action"] in ACTIONS
        and type(obj["add"]) is int
        and 0 <= obj["add"] <= 3
    ):
        return result
    result.update(
        valid_contract=True,
        action_ok=obj["action"] == expected["action"],
        exact=obj == expected,
        predicted=obj["action"],
        ticket_ok=obj["ticket"] == expected["ticket"],
        add_ok=obj["add"] == expected["add"],
    )
    return result


def ask(body, port):
    data = json.dumps(body).encode()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data,
        {"Content-Type": "application/json"},
    )
    start = time.perf_counter_ns()
    with opener.open(req, timeout=60) as f:
        answer = json.load(f)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    choice = answer["choices"][0]
    return dict(
        raw=choice["message"].get("content") or "",
        reason=choice["finish_reason"],
        elapsed_ms=round(elapsed, 3),
        prompt_tokens=answer["usage"]["prompt_tokens"],
        completion_tokens=answer["usage"]["completion_tokens"],
        cached=answer["usage"].get("prompt_tokens_details", {}).get("cached_tokens"),
        build=answer.get("system_fingerprint"),
    )


def run(args):
    import pynvml as nv

    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByIndex(0)

    def check():
        big = [
            p
            for p in nv.nvmlDeviceGetComputeRunningProcesses(gpu)
            if (p.usedGpuMemory or 0) > 1024**3
        ]
        if len(big) != 1 or big[0].usedGpuMemory < 12000 * 2**20:
            raise RuntimeError("check CUDA placement")
        temp = nv.nvmlDeviceGetTemperature(gpu, nv.NVML_TEMPERATURE_GPU)
        if temp >= 83:
            raise RuntimeError("GPU temperature limit reached")
        return {
            "gpu_mib": nv.nvmlDeviceGetMemoryInfo(gpu).used // 2**20,
            "core_c": temp,
        }

    args.out.mkdir(exist_ok=False, parents=True)
    rows = fixtures()
    rng = random.Random(330)
    first = [0, 1] * (len(rows) // 2)
    rng.shuffle(first)
    start = dict(
        utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        version=VERSION,
        gpu=nv.nvmlDeviceGetName(gpu),
        power_limit_w=nv.nvmlDeviceGetPowerManagementLimit(gpu) / 1000,
        driver=nv.nvmlSystemGetDriverVersion(),
        profile=args.profile,
        **check(),
        files={
            p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in ["evaluate.py", "cases.py"]
        },
    )
    (args.out / "config.json").write_text(json.dumps(start, indent=2) + "\n")
    for mode in [False, True, True, False]:
        ask(payload(fixtures(1, seed=8810)[0], mode), args.port)
    with (args.out / "responses.jsonl").open("x") as f:
        for n, row in enumerate(rows):
            for position, k in enumerate([first[n], 1 - first[n]]):
                rec = dict(
                    index=n,
                    ticket=row["input"]["ticket"],
                    stratum=row["stratum"],
                    mode="schema" if k else "prompt",
                    position=position,
                    **check(),
                )
                try:
                    rec.update(ask(payload(row, k), args.port))
                except (OSError, ValueError, KeyError, IndexError) as err:
                    rec.update(raw="", error=type(err).__name__)
                rec.update(grade(rec["raw"], row["expected"]))
                print(json.dumps(rec, separators=(",", ":")), file=f, flush=True)
            if (n + 1) % 12 == 0:
                print(n + 1, "pairs", flush=True)
    (args.out / "COMPLETE").write_text("ok\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--profile", choices=["gsq-iq3", "ud-iq4"], required=True)
    p.add_argument("--port", type=int, default=18641)
    run(p.parse_args())
