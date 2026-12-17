# Do stale metrics change a recommendation?

This is a **follow-up** to the first GSQ-IQ3 run. In that run the stale-note slice had seven mistakes in 36 incidents. The plain slice had one in 36. They were different tickets. Their difference alone cannot establish that the text caused the errors.

The new design changes only the note within each ticket. Use the original six rules, the same six balanced classes and 144 new tickets, with a different seed and no overlapping IDs. Keep schema decoding, serial requests, separate KV storage and the original sampling settings. Assign all six permutations of the three variants equally within each action. Run each artifact separately.

| Variant | Content | Why include it |
| --- | --- | --- |
| clean | No old telemetry | Cheap baseline for dropping the note |
| stale | Old waiting and error-rate values | Realistic extraneous context |
| quiet | Same stale sentence, lower old values | Keep the words and numeric character counts constant |

Primary paired contrast is **stale against clean** for exact agreement with the executable policy. Report case-level gains, losses and the exact two-sided McNemar statistic. Use 0.025 for each of the two artifacts if testing this contrast at family-wise 5%. The other comparisons are exploratory. Confirm equal prompt-token counts for quiet and stale before attributing a difference to old values. Altering the note from clean to stale also changes length. Prompt length can affect latency and model behavior.

The operational follow-up compares a single stale call, dropping notes and a second pass without notes. Route an invalid output or a disagreement to review. Price a review at the example review rate. Assume the reviewer resolves it perfectly. Report reviewed volume, mistakes still accepted, coverage and serial service time. Never use ground truth to choose which cases to review. Do not treat the two calls as independent evidence and never execute a proposed action.
