"""Re-score the complete paired artifact; no model, GPU or network required."""

from pathlib import Path
from statistics import median, mean
import argparse
import csv
import hashlib
import json
import math
import random

from cases import ACTIONS, fixtures
from evaluate import grade

MODES = ("prompt", "schema")


def binomial_upper(errors, n, confidence):
    """One-sided Clopper-Pearson. Use the binomial CDF and bisection."""
    if n <= 0 or not 0 <= errors <= n or not 0 < confidence < 1:
        raise ValueError("bad binomial inputs")
    if errors == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(90):
        p = (lo + hi) / 2
        cdf = sum(
            math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(errors + 1)
        )
        if cdf > 1 - confidence:
            lo = p
        else:
            hi = p
    return hi


def paired(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("unmatched groups")
    changes = [int(y["exact"]) - int(x["exact"]) for x, y in zip(a, b, strict=True)]
    wins = changes.count(1)
    losses = changes.count(-1)
    ties = changes.count(0)
    n = wins + losses
    # Conditional two-sided exact McNemar test.
    p = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n)
    rng = random.Random(301)
    delta = sorted(
        100 * sum(rng.choices(changes, k=len(changes))) / len(changes)
        for _ in range(10000)
    )
    return dict(
        pairs=len(a),
        gained=wins,
        lost=losses,
        unchanged=ties,
        delta_pp=100 * mean(changes),
        low_pp=delta[249],
        high_pp=delta[9749],
        mcnemar_p=p,
    )


def scenario_loss(row, prices):
    if not row["valid_contract"]:
        return prices["review_invalid"]
    if row["exact"]:
        return 0.0
    if row["truth"] == "isolate":
        return prices["miss_isolate"]
    if row["truth"] == "page":
        return prices["miss_page"]
    if row["predicted"] == "scale" and row["truth"] != "scale":
        return prices["false_scale"]
    return prices["other_wrong"]


def load(profile):
    info = json.loads((profile / "config.json").read_text())
    if not (profile / "COMPLETE").exists() or info["profile"] != profile.name:
        raise ValueError("invalid run")
    for path, sha in info["files"].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != sha:
            raise ValueError("code version mismatch")
    rows = [
        json.loads(line)
        for line in (profile / "responses.jsonl").read_text().splitlines()
    ]
    cases = fixtures()
    if len(rows) != 2 * len(cases):
        raise ValueError("partial evaluation")
    grouped = {m: [] for m in MODES}
    for i, case in enumerate(cases):
        pair = rows[2 * i : 2 * i + 2]
        if {r["mode"] for r in pair} != set(MODES) or [r["position"] for r in pair] != [
            0,
            1,
        ]:
            raise ValueError("invalid pair")
        for r in pair:
            if (
                r["index"] != i
                or r["ticket"] != case["input"]["ticket"]
                or r["stratum"] != case["stratum"]
            ):
                raise ValueError("unmatched case")
            scored = grade(r["raw"], case["expected"])
            if any(r[k] != v for k, v in scored.items()):
                raise ValueError("score drift")
            r["truth"] = case["expected"]["action"]
            grouped[r["mode"]].append(r)
    return grouped


def summary(rows, policy):
    n = len(rows)
    critical = [r for r in rows if r["truth"] in policy["critical_actions"]]
    missed = sum(not r["exact"] for r in critical)
    upper = binomial_upper(missed, len(critical), policy["confidence"])
    durations = sorted(r["elapsed_ms"] for r in rows if "elapsed_ms" in r)
    p95 = durations[math.ceil(0.95 * len(durations)) - 1] if durations else None
    acc = mean(r["exact"] for r in rows)
    contract = mean(r["valid_contract"] for r in rows)
    loss = (
        sum(
            weight
            * mean(
                scenario_loss(r, policy["example_cost_usd"])
                for r in rows
                if r["truth"] == truth
            )
            for truth, weight in policy["case_mix"].items()
        )
        * 10000
    )
    checks = dict(
        exact=acc >= policy["exact_min"],
        contract=contract >= policy["contract_min"],
        critical=missed <= policy["max_observed_critical_misses"],
        risk=upper <= policy["critical_miss_upper_bound_max"],
        latency=p95 is not None and p95 <= policy["p95_latency_ms_max"],
        transport=len(durations) == n,
    )
    return dict(
        n=n,
        transport_errors=n - len(durations),
        valid_json=sum(r["valid_json"] for r in rows),
        valid_contract=sum(r["valid_contract"] for r in rows),
        exact=sum(r["exact"] for r in rows),
        exact_pct=100 * acc,
        action_correct=sum(r["action_ok"] for r in rows),
        wrong_but_valid=sum(r["valid_contract"] and not r["exact"] for r in rows),
        critical_n=len(critical),
        critical_misses=missed,
        miss_upper_pct=upper * 100,
        p50_ms=median(durations) if durations else None,
        p95_ms=p95,
        generated=sum(r.get("completion_tokens", 0) for r in rows),
        example_loss_per_10k=loss,
        decision="PASS" if all(checks.values()) else "HOLD",
        reasons=" ".join(k for k, v in checks.items() if not v),
    )


def save(path, rows):
    with path.open("w", newline="") as out:
        w = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(
                {k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()}
            )


def run(root, dest, policy, profiles):
    if (
        set(policy["case_mix"]) != set(ACTIONS)
        or not math.isclose(sum(policy["case_mix"].values()), 1)
        or min(policy["case_mix"].values()) < 0
    ):
        raise ValueError("invalid case mix")
    if [
        json.loads(line) for line in Path("cases.jsonl").read_text().splitlines()
    ] != fixtures():
        raise ValueError("cases changed")
    dest.mkdir(exist_ok=True, parents=True)
    stats = []
    deltas = []
    cuts = []
    failures = []
    matrix = []
    by_profile = {}
    for profile in profiles:
        groups = load(root / profile)
        by_profile[profile] = groups
        deltas.append(
            dict(
                baseline=profile + "/prompt",
                candidate=profile + "/schema",
                **paired(groups["prompt"], groups["schema"]),
            )
        )
        for mode, rs in groups.items():
            label = dict(profile=profile, mode=mode)
            stats.append({**label, **summary(rs, policy)})
            for r in rs:
                if not r["exact"]:
                    failures.append(
                        dict(
                            **label,
                            index=r["index"],
                            ticket=r["ticket"],
                            truth=r["truth"],
                            predicted=r["predicted"],
                            contract_ok=r["valid_contract"],
                            action_ok=r["action_ok"],
                            ticket_ok=r["ticket_ok"],
                            add_ok=r["add_ok"],
                        )
                    )
            for truth in ACTIONS:
                matrix.append(
                    dict(
                        **label,
                        truth=truth,
                        **{
                            a: sum(
                                r["truth"] == truth
                                and (r["predicted"] or "invalid") == a
                                for r in rs
                            )
                            for a in (*ACTIONS, "invalid")
                        },
                    )
                )
            for key in ["truth", "stratum", "position"]:
                for val in sorted({r[key] for r in rs}):
                    filtered = [r for r in rs if r[key] == val]
                    cuts.append(
                        dict(
                            **label,
                            slice=key,
                            value=val,
                            n=len(filtered),
                            exact=sum(r["exact"] for r in filtered),
                            contract=sum(r["valid_contract"] for r in filtered),
                        )
                    )
    if len(profiles) == 2:
        a, b = profiles
        for mode in MODES:
            deltas.append(
                dict(
                    baseline=a + "/" + mode,
                    candidate=b + "/" + mode,
                    **paired(by_profile[a][mode], by_profile[b][mode]),
                )
            )
    for name, rows in [
        ("summary", stats),
        ("paired", deltas),
        ("slices", cuts),
        ("confusion", matrix),
        ("errors", failures),
    ]:
        if rows:
            save(dest / (name + ".csv"), rows)
        elif name == "errors":
            (dest / "errors.csv").write_text(
                "profile,mode,index,ticket,truth,predicted,contract_ok,action_ok,ticket_ok,add_ok\n"
            )
    for row in stats:
        print(
            row["profile"],
            row["mode"],
            row["exact"],
            "/",
            row["n"],
            row["decision"],
            row["reasons"],
        )
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results"))
    p.add_argument("--dest", type=Path, default=Path("results"))
    p.add_argument("--policy", type=Path, default=Path("policy.json"))
    p.add_argument("--profiles", nargs="+", default=["gsq-iq3", "ud-iq4"])
    p.add_argument(
        "--enforce",
        action="store_true",
        help="exit 2 if the selected candidate is held",
    )
    p.add_argument("--mode", choices=MODES, default="schema")
    args = p.parse_args()
    rows = run(args.root, args.dest, json.loads(args.policy.read_text()), args.profiles)
    if (
        args.enforce
        and next(
            r
            for r in rows
            if r["profile"] == args.profiles[-1] and r["mode"] == args.mode
        )["decision"]
        == "HOLD"
    ):
        raise SystemExit(2)
