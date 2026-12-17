"""Audit the follow-up, then compare stale context, sanitization and disagreement review."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from cases import VERSION
from evaluate import grade
from report import paired, summary, save, scenario_loss
from stale import SEED, NOTES, schedule


def load(root):
    cfg = json.loads((root / "config.json").read_text())
    if not (root / "COMPLETE").exists() or (
        cfg["version"],
        cfg["profile"],
        cfg["seed"],
    ) != (VERSION, root.name, SEED):
        raise ValueError("bad run")
    for p, sha in cfg["files"].items():
        if hashlib.sha256(Path(p).read_bytes()).hexdigest() != sha:
            raise ValueError("bad source version")
    groups = {v: [] for v in NOTES}
    source = map(json.loads, (root / "responses.jsonl").read_text().splitlines())
    for (meta, item), r in zip(schedule(), source, strict=True):
        if any(r[k] != v for k, v in meta.items()):
            raise ValueError("unmatched case")
        if any(r[k] != v for k, v in grade(r["raw"], item["expected"]).items()):
            raise ValueError("score mismatch")
        if "error" in r or r["cached"] != 0 or r["reason"] != "stop":
            raise ValueError("incomplete or cached response")
        groups[r["variant"]].append(dict(**r, truth=item["expected"]["action"]))
    return groups


def accepted(rows):
    """Operational routing. Deliberately has no access to the labels."""
    if not rows or any(not r["valid_contract"] for r in rows):
        return False
    return all(json.loads(r["raw"]) == json.loads(rows[0]["raw"]) for r in rows[1:])


def replay(policy, *groups):
    prices = policy["example_cost_usd"]
    rows = []
    for group in zip(*groups, strict=True):
        if len({r["ticket"] for r in group}) != 1:
            raise ValueError("unmatched ticket")
        ok = accepted(
            [{"raw": r["raw"], "valid_contract": r["valid_contract"]} for r in group]
        )
        r = group[0]
        rows.append(
            dict(
                truth=r["truth"],
                accepted=ok,
                wrong=ok and not r["exact"],
                critical=r["truth"] in policy["critical_actions"],
                loss=scenario_loss(r, prices) if ok else prices["review_invalid"],
                ms=sum(r["elapsed_ms"] for r in group),
                generated=sum(r["completion_tokens"] for r in group),
            )
        )

    def weighted(key):
        return sum(
            weight * mean(r[key] for r in rows if r["truth"] == action)
            for action, weight in policy["case_mix"].items()
        )

    n = len(rows)
    kept = sum(r["accepted"] for r in rows)
    mistakes = sum(r["wrong"] for r in rows)
    return dict(
        n=n,
        accepted=kept,
        reviewed=n - kept,
        coverage_pct=100 * kept / n,
        wrong_accepted=mistakes,
        conditional_risk_pct=100 * mistakes / kept if kept else None,
        critical_wrong_accepted=sum(r["critical"] and r["wrong"] for r in rows),
        total_output_tokens=sum(r["generated"] for r in rows),
        p95_model_ms=sorted(r["ms"] for r in rows)[math.ceil(0.95 * n) - 1],
        reweighted_reviews_per_10k=10000 * (1 - weighted("accepted")),
        example_loss_per_10k=10000 * weighted("loss"),
        serial_service_hours_per_10k=weighted("ms") * 10000 / 3_600_000,
    )


def run(root, dest, policy, profiles):
    stats = []
    contrasts = []
    routing = []
    disagreements = []
    for profile in profiles:
        groups = load(root / profile)
        for version, rs in groups.items():
            stats.append(dict(profile=profile, variant=version, **summary(rs, policy)))
        for a, b in (("clean", "stale"), ("clean", "quiet"), ("quiet", "stale")):
            if [r["ticket"] for r in groups[a]] != [r["ticket"] for r in groups[b]]:
                raise ValueError("unmatched groups")
            pairs = list(zip(groups[a], groups[b], strict=True))
            contrasts.append(
                dict(
                    profile=profile,
                    baseline=a,
                    candidate=b,
                    equal_input_tokens=sum(
                        x["prompt_tokens"] == y["prompt_tokens"] for x, y in pairs
                    ),
                    changed_action=sum(
                        x["predicted"] != y["predicted"] for x, y in pairs
                    ),
                    **paired(groups[a], groups[b]),
                )
            )
        for triple in zip(*groups.values(), strict=True):
            if len({r["raw"] for r in triple}) > 1:
                disagreements.append(
                    dict(
                        profile=profile,
                        index=triple[0]["index"],
                        ticket=triple[0]["ticket"],
                        truth=triple[0]["truth"],
                        **{r["variant"]: r["predicted"] for r in triple},
                    )
                )
        for label, keys in [
            ("keep", ("stale",)),
            ("drop", ("clean",)),
            ("review", ("stale", "clean")),
        ]:
            routing.append(
                dict(
                    profile=profile,
                    policy=label,
                    **replay(policy, *(groups[k] for k in keys)),
                )
            )
    dest.mkdir(exist_ok=True, parents=True)
    save(dest / "stale.csv", stats)
    save(dest / "contrasts.csv", contrasts)
    save(dest / "routing.csv", routing)
    if disagreements:
        save(dest / "changed.csv", disagreements)
    else:
        (dest / "changed.csv").write_text(
            "profile,index,ticket,truth,clean,stale,quiet\n"
        )
    return stats, contrasts, routing


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results/stale"))
    p.add_argument("--dest", type=Path, default=Path("results"))
    p.add_argument("--profiles", nargs="+", default=["gsq-iq3", "ud-iq4"])
    args = p.parse_args()
    run(
        args.root, args.dest, json.loads(Path("policy.json").read_text()), args.profiles
    )
