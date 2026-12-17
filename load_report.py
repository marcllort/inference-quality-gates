"""Paired serving comparisons. Never count replays of a ticket as independent incidents."""

from pathlib import Path
import argparse
import hashlib
import itertools
import json
import random

from cases import fixtures, VERSION
from evaluate import grade
from load_eval import SCHEDULE
from report import save, summary


def read(directory, layout):
    info = json.loads((directory / "config.json").read_text())
    if not (directory / "COMPLETE").exists() or (
        info["layout"],
        info["version"],
        info["profile"],
        info["mode"],
        info["schedule"],
    ) != (layout, VERSION, "gsq-iq3", "schema", [list(x) for x in SCHEDULE]):
        raise ValueError("unexpected serving configuration")
    for path, digest in info["files"].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"source mismatch {path}")
    rows = [
        json.loads(line)
        for line in (directory / "responses.jsonl").read_text().splitlines()
    ]
    cases = fixtures()
    if len(rows) != len(cases) * sum(map(len, SCHEDULE)):
        raise ValueError("incomplete replay")
    result = {}
    for block, clients in enumerate(SCHEDULE):
        order = list(range(len(cases)))
        random.Random(3890 + block).shuffle(order)
        for level in clients:
            batch, rows = rows[: len(cases)], rows[len(cases) :]
            checked = []
            for rank, (r, i) in enumerate(zip(batch, order, strict=True)):
                case = cases[i]
                if (r["index"], r["ticket"], r["block"], r["clients"], r["rank"]) != (
                    i,
                    case["input"]["ticket"],
                    block,
                    level,
                    rank,
                ):
                    raise ValueError("mismatched assignment")
                verify = grade(r["raw"], case["expected"])
                if any(r[k] != v for k, v in verify.items()):
                    raise ValueError("replay mismatch")
                if not 0 <= r["start_ms"] < r["done_ms"] or (
                    "error" not in r
                    and (
                        r["cached"] != 0
                        or not 0
                        < r["elapsed_ms"]
                        <= r["done_ms"] - r["start_ms"] + 0.005
                    )
                ):
                    raise ValueError("timing or prompt reuse")
                r["truth"] = case["expected"]["action"]
                checked.append(r)
            result[layout, level, block] = sorted(checked, key=lambda r: r["index"])
    return result


def compare(a, b):
    if (a["ticket"], a["truth"]) != (b["ticket"], b["truth"]):
        raise ValueError("mismatched incident")
    valid = a["valid_contract"] and b["valid_contract"]
    return dict(
        raw_change=a["raw"] != b["raw"],
        invalid_pair=not valid,
        object_change=valid and json.loads(a["raw"]) != json.loads(b["raw"]),
        action_change=valid and a["predicted"] != b["predicted"],
        gained=not a["exact"] and b["exact"],
        lost=a["exact"] and not b["exact"],
    )


def run(root, dest, policy):
    data = {**read(root / "separate", "separate"), **read(root / "unified", "unified")}
    stats = []
    for (layout, clients, block), group in data.items():
        events = sorted(
            (r[k], delta)
            for r in group
            for (k, delta) in [("start_ms", 1), ("done_ms", -1)]
        )
        peak = max(itertools.accumulate(delta for _, delta in events))
        if peak != clients:
            raise ValueError("client overlap does not match the design")
        span = max(r["done_ms"] for r in group) / 1000
        stats.append(
            dict(
                layout=layout,
                clients=clients,
                block=block,
                peak=peak,
                seconds=span,
                req_s=len(group) / span,
                **summary(group, policy),
            )
        )
    deltas = []
    for a, b in itertools.combinations(sorted(data), 2):
        diffs = [
            name
            for name, x, y in zip(("layout", "clients", "repeat"), a, b, strict=True)
            if x != y
        ]
        if len(diffs) != 1:
            continue
        pairs = [compare(x, y) for x, y in zip(data[a], data[b], strict=True)]
        deltas.append(
            dict(
                change=diffs[0],
                baseline="/".join(map(str, a)),
                candidate="/".join(map(str, b)),
                n=len(pairs),
                **{k: sum(r[k] for r in pairs) for k in pairs[0]},
            )
        )
    dest.mkdir(exist_ok=True, parents=True)
    save(dest / "load.csv", stats)
    save(dest / "drift.csv", deltas)
    return stats, deltas


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results/load"))
    p.add_argument("--dest", type=Path, default=Path("results"))
    args = p.parse_args()
    run(args.root, args.dest, json.loads(Path("policy.json").read_text()))
