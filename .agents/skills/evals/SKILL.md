---
name: evals
description: Rules for any work on a prompt eval: adding or changing its cases, labels, inputs or scoring, running it, reading its results, or changing a prompt or code it judges. Use whenever a change touches `pipelines/tests/prompts/` or a prompt an eval covers.
---

# Evals

Evals measure; they are not tuned against.

- Write down the cases and their labels before any prompt or code change the eval will judge, and don't change them afterwards.
- A label names its source (research, a person's edit, an official record), never the agent's own reading made for the eval.
- Keep a held-out part that is never used to look at failures or write fixes; report it on its own.
- A changed case, label or input after a run starts a new baseline. Don't compare it with the earlier score, and say so in the report.
- When an eval's misses drive a fix, say in the same reply that the next run on those cases is not a fair measure.
- Feed an eval what a run reads: the stored law versions and the pipeline's own steps, not a stand-in, unless the report names the stand-in.
