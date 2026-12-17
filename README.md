# When valid JSON is the wrong decision

**Should an incident dispatcher graduate from shadow mode?** A support team wants a model to route alerts, page the right responder and recommend replica counts. A parse error is easy to catch. A confident `observe` in place of `page` can leave an outage unattended.

I ran two local Qwen4-35B-A3B artifacts on one RTX 3090. All **576** primary responses passed the JSON contract. Every tested configuration failed a release gate set [before scoring](docs/decision.md). For these structured inputs I would ship the [executable policy](cases.py). Nothing in this project performs a proposed action.

![Contract validity, exact agreement and upper confidence limits for critical miss risk](figures/gate.png)

[Primary scores](results/summary.csv) · [Every error](results/errors.csv) · [Paired comparisons](results/paired.csv) · [Serving drift](results/drift.csv) · [Review economics](results/routing.csv) · [Reproduce](#reproduce)

## A release review

| Artifact | Decoding | Contract | Exact record | Critical misses | 95% upper limit | p95 response | Gate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| GSQ-IQ3 | Prompt | 144/144 | 133/144 | 2/48 | 12.54% | 426 ms | Hold |
| GSQ-IQ3 | Schema | 144/144 | 133/144 | 2/48 | 12.54% | 428 ms | Hold |
| UD-IQ4 | Prompt | 144/144 | 127/144 | 1/48 | 9.51% | 399 ms | Hold |
| UD-IQ4 | Schema | 144/144 | 127/144 | 1/48 | 9.51% | 399 ms | Hold |

The [example policy](policy.json) requires 100% contract validity, ≥95% exact records, zero observed critical mistakes, an upper critical miss rate of ≤2%, p95 ≤1,500 ms and no transport failures. An incident is critical when the correct action is page or isolate. A wrong ticket or replica count also fails the exact check.

**The sample cannot certify 2% risk.** Even zero misses in 48 independent cases would give a 6.05% upper limit. It would take at least 149 independent critical cases with no misses for the one-sided 95% bound to fall below 2%. Replaying seeds or duplicating a template cannot create independent evidence. These synthetic cases exercise known rules. The population assumption remains unverified.

### What changes when the API enforces a schema?

Each ticket gets a prompt-only call and a constrained call in balanced randomized order. The messages, seed, greedy decoding and token cap are identical. In the constrained call the API receives a JSON schema. The grader rejects extra keys, duplicate keys, invalid numeric constants, unknown actions, booleans masquerading as integers, invalid ranges and malformed objects. Then it compares every field with the policy.

The exact pass/fail vector was identical across the two modes for each artifact. Did the server silently ignore the schema? A separate [positive control](schema_check.py) asks for the literal word `SKIP`, then imposes a conflicting one-value JSON schema. Both [GSQ](results/gsq-iq3/canary.json) and [UD](results/ud-iq4/canary.json) returned the word first and the required object second. This verifies a working constraint path. With zero format failures in the original sample, the primary test has no observed format deficit for a constraint to recover.

### Where did quality go?

![Schema confusion matrices for both artifacts](figures/confusion.png)

Both configurations tend to recommend observation where a stronger response is required. With schema decoding, GSQ correctly scaled 15 of 24 times and UD did so 8 of 24 times. UD got one more page case right. Changing GSQ to UD gained two exact records and lost eight. The observed difference was −4.17 percentage points, paired bootstrap interval −8.33 to 0.00 points, two-sided exact McNemar p = 0.109. This small, templated comparison does not establish a general ranking.

**The artifact changed.** The GPU model buffer grew from 13,373 to 18,656 MiB. The UD run had lower p95 latency in this session. The files came from different publishers. Quantization, conversion and other weight differences are confounded. The two artifacts also ran in separate time windows. See [model hashes, memory and serving flags](docs/models.md).

Audit the [144 synthetic tickets](cases.jsonl), [GSQ responses](results/gsq-iq3/responses.jsonl), [UD responses](results/ud-iq4/responses.jsonl), [slices](results/slices.csv) and [action matrices](results/confusion.csv). Find `R86-5479` in the tickets and both response files, apply the first matching rule by hand, then compare its score.

## Would the release behave the same under load?

The [capacity experiment](https://github.com/marcllort/inference-at-capacity/blob/main/docs/fleet.md) found timing and generated-text differences when server slot placement changed. This experiment asks whether an operator would actually receive a different recommendation. It uses GSQ-IQ3, fixed schema decoding and the same 144 tickets.

![Stable aggregate scores conceal gained and lost individual decisions](figures/drift.png)

With separate KV storage, a single client and four clients both scored **133/144 in both blocks**. Matching by ticket reveals four changed actions in block one and six in block two. The first block gained two correct answers, lost two and had one more critical miss. The improved throughput alone would hide this change.

A repeat control matters. Four clients with separate KV storage also changed six decisions between blocks. Those blocks change order and serving history. Even serial unified repeats differed on four decisions. These replays show operational drift under the measured conditions. They do not prove that concurrency alone caused it or identify a specific floating-point kernel.

[Raw separate replays](results/load/separate) · [Raw unified replays](results/load/unified) · [Latency and correctness per block](results/load.csv) · [All one-factor contrasts](results/drift.csv)

The harness alternates 1→4 and 4→1 clients. Each block shuffles tickets once, then reuses that order for both levels. It checks actual request overlap, cached tokens and source hashes. Layout sessions are sequential. These 1,152 replays cover 144 distinct cases. Accuracy is scored separately for each run.

## Can a second call make the recommendation safe?

The first run made seven mistakes in the stale-note slice and one in the plain slice. Those were different tickets. The [follow-up design](docs/stale-notes.md) uses 144 new tickets, six balanced presentation orders and three otherwise identical versions per ticket. The versions either omit the old measurements or mention old values that are high or low. Both old-value variants used the same number of prompt tokens on every ticket.

The primary contrast compares high stale readings to a clean note. GSQ fell from 131 to 122 exact records, gaining four and losing thirteen (p = 0.049). UD fell from 124 to 119, gaining one and losing six (p = 0.125). Neither clears the preselected 0.025 threshold per comparison. The pattern deserves investigation with real incidents. It does not establish a general effect of old values. The length-matched high vs low comparison changed 17 actions on GSQ and 10 on UD.

![Review workload and residual wrong decisions across three routing rules](figures/review.png)

Replay three policies against the measured outputs. Keep the stale note, drop it, or call twice and refer invalid or disagreeing objects to review. The router sees the two outputs without the labels. Assume a perfect reviewer on referred tickets.

| GSQ-IQ3 policy | Accepted | Wrong among accepted | Critical errors accepted | p95 model time | Example loss per 10k |
| --- | ---: | ---: | ---: | ---: | ---: |
| Keep the old note | 144 | 22 | 7 | 424 ms | $4,667 |
| Drop the note | 144 | 13 | 2 | 412 ms | $2,083 |
| Review disagreements | 127 | 9 | 2 | 830 ms | $2,154 |

The second opinion doubles model output tokens and still accepts two critical mistakes. Agreement can conceal a shared error. With this [illustrative mix and cost schedule](docs/decision.md), removing notes had lower modeled loss than disagreement review on both artifacts. Counts and latencies describe the balanced test. Dollars reweight each action to the assumed product mix and include review fees. They exclude inference cost, human delay and downstream recovery. Two-call time sums the paired serial measurements. No live reviewer participated.

[GSQ triples](results/stale/gsq-iq3) · [UD triples](results/stale/ud-iq4) · [All contrasts](results/contrasts.csv) · [Changed tickets](results/changed.csv) · [Policy replay](results/routing.csv)

## Reproduce

Python 3.12. The scorer, dataset generator, statistics and unit tests need only the standard library. Run from the repository root. No network, GPU, external judge or proprietary records are needed for offline scoring.

```bash
python -m unittest discover -s tests
python report.py
python load_report.py
python stale_report.py
# A deployment pipeline should reject this candidate. Exit 2 means HOLD.
python report.py --profiles gsq-iq3 ud-iq4 --mode schema --enforce
```

`make verify` re-scores everything into a temporary directory, compares the checked-in tables and verifies the expected gate exit. For charts, install `requirements.txt` in an isolated environment and run `python plot.py`. The two-sided McNemar test conditions on discordant pairs. The percentile bootstrap resamples paired tickets 10,000 times with a fixed seed. A zero-width interval for identical pair outcomes is a property of the empirical resample. It does not bound unseen failure modes.

### Collect new runs

Follow [the manifest](docs/models.md) and verify your weights. The live client expects exactly one large GPU worker with ≥12,000 MiB allocated, checks core temperature and sends requests to loopback. Use a fresh destination to avoid mixing experiments. Each complete collection writes raw JSONL, a configuration with harness hashes and a completion marker.

```bash
# Terminal 1. Set LLAMA, WEIGHTS and library search path as in the manifest.
KV_LAYOUT=separate bash scripts/llama.sh
```

```bash
# Terminal 2. First use the GSQ artifact. Repeat with UD after a restart.
profile=gsq-iq3
python evaluate.py --profile "$profile" --out "scratch/$profile"
python schema_check.py --out "scratch/$profile/canary.json"
python stale.py --profile "$profile" --out "scratch/stale/$profile"
# GSQ only. Restart the server with the matching KV_LAYOUT each time.
python load_eval.py --layout separate --out scratch/load/separate
# After restarting with KV_LAYOUT=unified
python load_eval.py --layout unified --out scratch/load/unified
# Once both artifacts and both replay layouts are complete
python report.py --root scratch --dest scratch/tables
python stale_report.py --root scratch/stale --dest scratch/tables
python load_report.py --root scratch/load --dest scratch/tables
```

## From demo to a production decision

For the structured fields in this demo, run the deterministic policy. If the real input is unstructured, test whether an extractor can recover fields with supporting evidence. Reject missing or contradictory data before routing. Keep execution behind independent permissions. Use grouped, time-separated and consented holdouts, review escalation errors with incident owners, and version the model, tokenizer, template, policy and serving configuration together. Include customer class, language, tool failure, stale context, load and high-cost edge cases. Keep user text out of monitoring labels.

A viable candidate would next need live shadow traffic, measured review time, representative prevalence, canary stop criteria and a safe rollback. Compare cost per **correct, timely** recommendation with the deterministic baseline. A healthy API can still make a bad decision, and a good candidate still needs a [safe Kubernetes rollout](https://github.com/marcllort/gpu-serving-on-kubernetes).
