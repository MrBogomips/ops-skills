---
summary: Designs, optimizes, surveys and reviews CI/CD pipelines, GitHub Actions first, for faster pull request feedback and fewer billed minutes, with blocking gates a change cannot switch off along with other code.
---

# delivery

Designs a new CI/CD pipeline or optimizes an existing one, GitHub Actions first, for pull request feedback
time and then billed minutes. You get a design proposal with its trade-offs, the workflows, a measure of
the recent runs when the repository has history, a security audit that follows the policy your project
chose, and the pipeline's blocking gates declared in a file that two checks hold the workflows to. It can
also describe an existing pipeline without judging it, and hand a review to the `delivery-reviewer` agent.

## Why

Pipelines get slow and costly in ways a quick rewrite does not catch: a path filter that runs nothing for a
folder nobody listed, caches saved from every pull request, gains claimed without a measure. This skill
measures the real runs first, scopes jobs to the changed paths only when the repository needs it and fails
open on unknown paths, keeps documentation-only changes away from the test suite, sizes the verification to each
branch's role with every job still running before a promotion, runs the nightly over what changed since its last
success, writes caches only from the integration branch, and says when the pipeline is worth looking at again. A blocking check is easy to switch off in the change it would have failed: the gates are
declared, and a check fails any change that loosens one together with other code.

## Usage

Ask in your own words; Claude Code picks the skill:

```text
We spend too many GitHub Actions minutes on this repo.
Set up CI/CD for this repo.
Review our GitHub Actions workflows for efficiency.
Describe the CI pipeline of this repo as it is.
Review this pull request's workflow changes.
```

On first use the skill records the project's settings and asks you once for what the repository does not
show. It proposes the design (which changes run which jobs, the trade-offs, the expected gain) and writes the
workflows once you approve. When it cannot ask you, its reply carries the proposal with the workflows it
wrote, and each open choice is marked as an assumption.

## Inputs and outputs

- **Tailoring file**: `.ops-skills/delivery.md`, or the path the project's `AGENTS.md` / `CLAUDE.md`
  gives, created on first use: security policy (`enforce`, `report` or `ignore`; `report` when you do not
  choose), cost context, required checks, platforms, integration branch, branch roles with their depth of verification,
  the gates and the path map, in a
  YAML front matter. Only known values are written. A project with a `cicd-pipelines` tailoring file
  (`.eng-skills/cicd-pipelines.md`) is migrated with `scripts/migrate_tailoring.py`; the old file is kept.
- **Run metrics**: the bundled `ci_metrics.py` script reads the repository's recent runs (50 by default)
  through `gh` and reports job durations, queue time, minutes estimated from job durations, duplicate runs,
  jobs skipped on a pull request that failed after merge, and the Actions caches by the ref that saved them. The "before" report goes into the proposal
  and into the pull request description or commit message, so a later session can compare against it. The
  "after" measure reruns the script with the same options, once the new pipeline has as many runs; until
  then you get the command to run later.
- **Workflows**: the new or revised files under `.github/workflows/`, and a change detector when the
  repository needs one.
- **Gate checks**: `scripts/delivery_gates.py`, copied to `.github/scripts/`, with two checks the pipeline
  runs: `map` (the declared gates, paths and branches match the jobs) and `guard` (a change that loosens a blocking
  gate carries nothing else). Exit 0 passed, 1 failed, 2 not run. List: `references/checks.md`.
- **Rules**: `references/rules.md`, identifiers `OPS-D1` to `OPS-D15` with fixed severities, `critical`
  included, each citing the shared efficiency patterns it realizes; proposals and findings cite them.
- **Survey**: a report in the fixed shape of `references/survey.md`, with `path:line` evidence and no
  findings.
- **Execution traces**: with `HARNESS_TRACE_DIR` set, each bundled script appends one event per run to
  `ops-skills.jsonl` in that folder (script, start, duration, outcome); without it, nothing is written.
- **Review**: the `delivery-reviewer` agent's report, with a findings table and a closing block a script can
  read.

## Requirements

Python 3 for the metrics and migration scripts (standard library only); PyYAML for the gate checks. The GitHub CLI `gh`, authenticated, to measure runs;
without it the design rests on reading the workflows, and the gains are marked as estimates.

## Limitations

- Run metrics come from GitHub only: on another platform the skill applies the same rules, and every gain is
  an estimate.
- It does not diagnose why a particular run failed, and it does not review the security of application code.
