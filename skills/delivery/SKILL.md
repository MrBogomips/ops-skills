---
name: delivery
description: Designs, optimizes, surveys and reviews CI/CD pipelines (GitHub Actions first) for pull request feedback time and billed minutes, with declared blocking gates that a change cannot loosen along with other code. Use when setting up or designing CI/CD for a repository, when pipelines are slow or costly or use too many Actions minutes, when every job runs on every change, when workflows are to be reviewed for efficiency or pipeline security, or when an existing pipeline is to be described as it is. On first use it creates a per-project tailoring file, `.ops-skills/delivery.md`, and migrates `.eng-skills/cicd-pipelines.md` when that exists. Not for diagnosing why a particular run failed, and not for a security review of application code.
---

# Delivery pipelines

You already know the common techniques: one run per change, cancelling superseded pull request runs, an aggregate
required check, timeouts, versions from one source, dependency caches. Apply them as usual. This skill adds what goes
wrong without it: measuring before and after, change scoping that fails open, documentation changes that run no
tests, a depth of verification per branch role, a nightly run over the day's changes only, caches written only from
the integration branch, a secret scan limited to the pull request, the security policy the project chose, blocking
gates declared in a file and guarded by a check, and when to look at the pipeline again.

Every verification is sized to the change it checks, and the full verification moves, it never disappears: each
design says where every job runs on the full change (the merge queue, the integration branch, the scheduled run, the
promotion).

Rules have identifiers and fixed severities in [references/rules.md](references/rules.md): cite them in proposals
and findings (`OPS-D7`), and never change a severity.

Priority: pull request feedback time first, billed minutes second. State every trade-off you make between them, or
against safety.

Paths to the skill's own files are relative to this skill's folder; every other path is relative to the target
project's root, where the script runs. Mechanisms per platform:
[references/github-actions.md](references/github-actions.md). For another platform, apply the same rules and check
its mechanisms in its official documentation.

Modes:

- **Design or optimize**: sections 1 to 10.
- **Survey** an existing pipeline, describing without judging: read the tailoring as in section 1, without creating
  it, then write the report in [references/survey.md](references/survey.md). No findings, no severities. A proposed
  tailoring file is a diff, written only after the person agrees.
- **Review**: hand it to the `delivery-reviewer` agent with the repository root, the tailoring path, the decisions
  folder if any and the base ref, not your own assessment. Show its report as it is.

## 1. Tailoring

Read the project's tailoring file: `.ops-skills/delivery.md`, or the path its `AGENTS.md` / `CLAUDE.md` gives.
If there is none, create `.ops-skills/delivery.md` from [assets/delivery.md](assets/delivery.md),
filling every value the repository shows, and tell the user it was created. For the keys the repository cannot
tell (security policy, cost context, required checks it cannot read), ask the user once, in one question. Write only
keys whose value is known; leave the others out, never a placeholder. The keys sit in the file's YAML front matter;
keys, sources and meaning: [references/configuration.md](references/configuration.md).

- **Migration**: if `.ops-skills/delivery.md` is missing and `.eng-skills/cicd-pipelines.md` exists, run
  `python3 "${CLAUDE_SKILL_DIR}/scripts/migrate_tailoring.py"` instead of starting from the template, then fill
  the keys the old file did not have. Tell the user the old file can go once the migration is committed.
- **Earlier form**: if the file holds its keys anywhere but in the YAML front matter (bullets, a fenced block in the
  body), rewrite it with the keys in the front matter, keeping every value and every key you do not know, and tell
  the user what moved.

- **Security policy** (`enforce` | `report` | `ignore`): if none is recorded, it is part of that question, with
  the offer to record the answer. With no answer, use `report` and say so, without writing it to the file.
- **Visibility**: ask `gh repo view --json visibility` first; fall back to the key; otherwise say it is unknown.
- **Integration branch**: the branch pull requests target, from the repository (default branch, branch rules).
- **Branches**: when the project promotes through branches (development, acceptance, pre-production, production),
  record each with its role and depth of verification in `branches`. For acceptance the team decides; advise.

## 2. Measure first

When the repository has run history, measure before designing:

```sh
python3 "${CLAUDE_SKILL_DIR}/scripts/ci_metrics.py" --repo OWNER/NAME --base <integration branch> \
  --record <session scratchpad>/ci-before --format md
```

- Keep the Markdown report: put it in the proposal and in the pull request description or commit message of the
  change. It is the "before" that section 9 compares against; the recording lives only in this session, and the old
  runs cannot be fetched again once newer ones push them past `--limit`.
- Leave `--branch` out: it filters out the pull request branches, and with them the "Skipped in PR, failed after
  merge" finding. Add `--workflow` only to narrow a repository with many unrelated workflows.
- Exit 1 prints one reason (no `gh`, no authentication, no runs). Then read the workflows statically and say in the
  proposal that the design rests on heuristics and that the expected gains are estimates.
- Reading the output: job p50/p95 and billable minutes show where pull request time and money go; a high queue p95
  is runner capacity, not YAML; duplicate runs mean a push and a pull request trigger fire for the same commit.
- Each "Skipped in PR, failed after merge" hit is a candidate to triage, not a confirmed scope miss: jobs skipped on
  pull requests by a branch condition (deploy only from the integration branch) show up too. A job that was skipped
  by change scoping and then failed is a scope miss (EFF-5): record it in the proposal, fix the map and add a
  detector test case for the path.
- Caches: entries saved from pull requests or other refs mean a writer saves outside the integration branch
  (OPS-D7); a total near the repository's cache limit means entries evict each other.

## 3. Propose the design before the YAML

Before writing any workflow, give a design proposal:

- **Scope → jobs map**: which changes run which jobs, the documentation split included, or "every other change runs
  everything" when no further scoping is needed.
- **Full verification**: per branch, how deep each change is verified, and where every job runs on the full change
  (merge queue, integration branch, scheduled run, promotion).
- **Trade-offs**: each one, with what it costs (time, minutes, coverage, maintenance).
- **Expected gain**: per job from the measured p50 and billable minutes, or marked as an estimate.
- **Gates**: the blocking checks the pipeline will have, as they go into the tailoring's `gates` (section 8).
- **Security findings** per section 7, with rule and severity, and the public-repository flag.

Wait for approval, then write the YAML. Edit directly only for a fix confined to one file. When the user cannot be
asked (a non-interactive run, or no way to put a question to the user in this session), put the proposal in the
reply and write the YAML after it, marking each open choice `Assumption:` with the alternative you did not take.

## 4. Caches: read everywhere, write only from the integration branch (OPS-D7)

Every cache is restored on every run and saved only by runs on the integration branch. Inventory every step that can
write a cache, not only the explicit cache steps: the built-in caches of setup actions (some save by default),
Docker `cache-to`, third-party actions with their own cache. Mechanisms and trade-offs:
[references/cache.md](references/cache.md).

## 5. Change scoping, sized to the repository (OPS-D3 to OPS-D6, OPS-D14)

Every pipeline, a single service included, splits off changes to documentation alone: they run the documentation's
own jobs and never the software's tests or builds (OPS-D14). Beyond that, scope jobs to the changed paths only when
both hold:

- the repository has several areas that build and test independently (services, packages, apps);
- pull request time or minutes go mostly to jobs unrelated to a typical change (from the metrics, or from the job
  list when there are none).

A single service, or a repository where every job is short, gets no area map: its detector only tells a docs-only
change from any other, and every other change runs everything. Say so in the proposal. Otherwise follow [references/change-scope.md](references/change-scope.md):
it covers the build tool's affected graph, the inventory of what each job reads, failing open on unknown paths, and
the full run after merge. The path map goes into the tailoring's `paths`, and the detector's tests take their cases
from it.

## 6. Depth per branch and the scheduled run (OPS-D6, OPS-D13, OPS-D15)

- **Promotions**: a change to a pre-production or production branch runs every job and blocks (OPS-D13), whatever
  the tailoring says about other branches.
- **Development branch**: when quick same-day integrations matter, it may be `light`: slow suites (end-to-end, load,
  long back-tests) are `deferred` and run in the scheduled run and before the promotion. Name each deferred job and
  where it runs; never defer a job without a scheduled run or a promotion that runs it.
- **Scheduled run**: a nightly verifies what changed since its last successful run, falls back to everything when
  there is none, and runs nothing when nothing changed (OPS-D15). Full-history scans stay whole.
- Mechanisms: [references/change-scope.md](references/change-scope.md) and
  [references/github-actions.md](references/github-actions.md).

## 7. Secret scan and security audit (OPS-D8 to OPS-D12)

- **Secret scan**: on pull requests, scan only the commits of the pull request, not the whole history.
- **Audit**: run the checks in [references/security-audit.md](references/security-audit.md) and act on each finding
  as the policy says: `enforce` fixes it in the design, `report` lists it in the proposal and leaves the workflow as
  it is, `ignore` skips the audit.
- **Under `ignore`**: keep the existing hardening (pins, permissions), and write least-privilege defaults into any
  YAML written from scratch, as under every policy.
- **Public repository**: whatever the policy, flag it to the human in the proposal, with the findings that matter
  more because of it (fork pull requests, `pull_request_target`).

## 8. Declare the gates and wire the checks (OPS-D1, OPS-D2)

- Write every blocking check into the tailoring's `gates`: the required checks, the aggregate job and each job it
  needs whose failure stops the merge. Non-blocking checks the project relies on go in with `blocking: false`.
- Copy [scripts/delivery_gates.py](scripts/delivery_gates.py) to `.github/scripts/delivery_gates.py` and run its two
  checks in a job of their own, declared as a blocking gate and required by the branch rules, as
  [references/checks.md](references/checks.md) shows; never as steps of a gated job. Run `map` locally before
  proposing.
- A change that removes or loosens a gate goes in a pull request of its own; the `guard` check fails it otherwise.
  When your own design loosens a gate, split it out and say so.
- A single-job pipeline still declares its one gate: the guard is what keeps the next change from switching it off.

## 9. Measure after, with the same method

Once the new pipeline has as many runs as the first measure covered, run the script again with the same
options (`--base`, `--workflow`, `--limit`) into `<session scratchpad>/ci-after`, and report before and after side by
side. The "before" is the report kept in section 2 (the proposal, the pull request or the commit message); replay it
with `--input <session scratchpad>/ci-before` only when that recording still exists. If too few runs exist yet, say
so and give the exact command for later. Never compare a measured "before" with an estimated "after" without saying
which is which.

Every optimization is an experiment (EFF-6): if the "after" is worse on feedback time or minutes than the "before",
with nothing gained in coverage, propose reverting it. The bundled scripts record their runs as execution traces when
the environment variable `HARNESS_TRACE_DIR` is set; you need do nothing for that.

## 10. When to look again

End the reply with the commit the review was based on (`git rev-parse HEAD`) and the conditions that call for a new
review, each checkable from that commit:

- workflow, detector or tailoring files changed since: `git log --oneline <sha>..HEAD -- .github/ .ops-skills/`;
- new project manifests or top-level folders (not every added file): `git diff --name-only --diff-filter=A
  <sha>..HEAD`, read for manifests and new first path segments;
- lockfile churn (cache keys and install times move): `git log --oneline <sha>..HEAD -- <lockfiles>`;
- merged pull requests since the review at least as many as the runs the measure read (`--limit`), enough to measure
  again: `gh pr list --state merged --base <integration branch> --search "merged:>=<review date>" --limit <n>`
  (squash merges leave no merge commit to count with `git log`).

## Common mistakes

| Mistake | Instead |
|---|---|
| A path map that lists known areas and lets anything else run nothing | Unknown paths run everything; test a new top-level folder |
| Dropping a setup action's `cache:` line and calling the cache disabled | Check the action's default: some cache unless told not to |
| `--branch main` on the metrics script | No `--branch`, or the pull request runs disappear from the scope-miss finding |
| Treating every scope-miss hit as a bug | Triage: branch-gated jobs are skipped on pull requests by design |
| An area map on a single-service repository | Only the docs-only split; the section 5 test says when a map pays |
| A docs-only change that runs the test suite | The documentation split, in every pipeline (OPS-D14) |
| A nightly that re-runs the whole repository | The changes since its last successful run (OPS-D15) |
| A lighter verification on a release or production branch | Every job, blocking, before a promotion (OPS-D13) |
| Turning a gate off in the change it blocks | A pull request of its own; the guard fails a mixed one |
| Findings with a severity of your own | The rule's severity from the catalog, cited by identifier |
| YAML first, rationale after | Proposal first; in a non-interactive run, proposal then YAML with assumptions |
