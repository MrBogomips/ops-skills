---
checks:
  - id: delivery-map
    run: "python3 .github/scripts/delivery_gates.py map"
    rules: [OPS-D1, OPS-D2, OPS-D6, OPS-D13]
  - id: gate-guard
    run: "python3 .github/scripts/delivery_gates.py guard"
    rules: [OPS-D1]
---

# Executable checks

Both checks are subcommands of one script, `scripts/delivery_gates.py`, that the skill copies into the project at
`.github/scripts/delivery_gates.py` when it declares the gates. They read the tailoring file
`.ops-skills/delivery.md` (`--tailoring` for another path) and the workflows under `.github/workflows/`.

The script needs Python 3.9 or later and PyYAML; add `pip install pyyaml` before it when the runner's Python lacks
it.

Both checks are cheap: they read the tailoring file and the workflows, never build or test, and run on every change.

When the environment variable `HARNESS_TRACE_DIR` names a folder, each run appends one event to `ops-skills.jsonl`
there, with the check's outcome and duration only; without the variable nothing is written.

Exit status: `0` passed, `1` failed, `2` not run (no tailoring file, no workflows, PyYAML missing, a base that
cannot be resolved). The reason is printed on the last line. A check that did not run is reported as not run, never
as passed.

## `delivery-map`

Compares the declared map with the workflows:

- every `gates[].stage`, every `paths[].stages[]` and every `branches[].deferred[]` is the identifier of a job in a
  workflow;
- the job of a blocking gate has no `continue-on-error: true`;
- a pipeline with jobs declares at least one gate;
- every declared branch has a known `role` and `verification`, a `pre-production` or `production` branch is verified
  `full` (OPS-D13), and only a `light` branch defers jobs (OPS-D6).

## `gate-guard`

Compares the change with its base: the merge base of `HEAD` and `--base`, by default `origin/$GITHUB_BASE_REF` in a
pull request run, otherwise `origin/HEAD`. A gate is loosened when, from base to head:

- a blocking gate disappears, becomes non-blocking, moves to another job or answers fewer rules;
- the job of a blocking gate disappears from the workflows or starts continuing on error.

A loosening alone, with changes only to the tailoring file and the workflows, passes and is printed as a notice for
the reviewer. A loosening together with any other file fails. The checkout must contain the base: `fetch-depth: 0`,
or a fetch of the base branch.

In a workflow, as a job of its own, never as steps of a gated job: a gated job set to continue on error would
carry the guard's failure with it, and a failed build would skip it.

```yaml
delivery-gates:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@<ref>
      with: { fetch-depth: 0 }
    - run: python3 -m pip install pyyaml
    - run: python3 .github/scripts/delivery_gates.py map
    - run: python3 .github/scripts/delivery_gates.py guard
      if: github.event_name == 'pull_request'
```

The job is itself a blocking gate (`{id: delivery-gates, stage: delivery-gates, blocking: true, rules: [OPS-D1,
OPS-D2]}`) and a required check in the branch rules, or a job the aggregate required check needs. The guard cannot
catch a change that deletes its own job, since the head no longer runs it: the required check can, because it then
never reports.
