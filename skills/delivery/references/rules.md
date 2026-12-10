# Delivery rule catalog

Each rule has a stable ID and a fixed severity. A design follows them; a review cites them. An accepted ADR
whose `realizes` lists a rule adopts, specializes or waives it: then the ADR governs, and a review reports the
case under *Waived by the project* instead of as a finding. A proposed ADR waives nothing. The tailoring file
chooses a rule's variant where the *Variants* field names one; a variant is not a waiver.

Severity, on the shared scale plus one extension this plugin declares:

- **critical**: untrusted code can reach secrets or a write token;
- **high**: a defect that lets a broken change merge green, or a token or secret broader than the job needs;
- **medium**: a defect that a later change turns into a broken merge or an exposure;
- **low**: waste without exposure.

Fields: *Applies to* says where the rule applies and where it does not; *Variants* names the tailoring key of
`.ops-skills/delivery.md` and the values that switch it (`—`: none); *Verified by* says how it is checked: `check
<id>` is an executable check of [checks.md](checks.md); `review` is the reviewer's reading, with the criterion after
the colon; `tests` are the project's own tests; *Patterns* lists the shared efficiency patterns the rule realizes,
`EFF-1` to `EFF-6` (`—`: none).

Every verification is sized to the change it checks, and the full verification moves, it never disappears: a rule
that lets a change run less names where the rest runs (OPS-D6, OPS-D13, OPS-D15).

## Gates and path map

| ID | Severity | Rule | Applies to | Variants | Verified by | Patterns |
|---|---|---|---|---|---|---|
| OPS-D1 | high | Every blocking check of the pipeline is declared in the tailoring's `gates`, and a change that removes or loosens a gate carries nothing else. | Repositories whose pipeline blocks merges. Not to repositories with no blocking check. | — | check `gate-guard`, or review: a required check or aggregate job with no gate entry. | — |
| OPS-D2 | medium | The pipeline matches the declared map: every job named in `gates`, `paths` and `branches` exists, and the job of a blocking gate does not continue on error. | Repositories with a tailoring file that declares `gates` or `paths`. | — | check `delivery-map` | — |

## Change scoping and depth of verification

| ID | Severity | Rule | Applies to | Variants | Verified by | Patterns |
|---|---|---|---|---|---|---|
| OPS-D3 | high | Change scoping fails open: an unknown path, an empty or failed diff, an unresolved base, or an event with no recorded base to diff against runs every job. A push and a merge queue entry have none; the scheduled run diffs against its last successful run (OPS-D15). | Pipelines that select jobs by changed paths. Not to pipelines where every change runs everything. | `scoping`: `affected-graph` or `detector` | tests: the detector's unit tests, with the cases in [change-scope.md](change-scope.md); or review: the classifier's fall-through is "everything". | EFF-1 |
| OPS-D4 | high | The aggregate required check lists every job in its dependencies, accepts `skipped` only for jobs the change scoping or a declared deferral left out, and only when the change detection succeeded. | Pipelines with change scoping and an aggregate required check. | — | review: read the aggregate job's `needs` and its condition. | EFF-1 |
| OPS-D5 | medium | A workflow that produces a required check has no workflow-level path filter. | Workflows whose jobs are in `required_checks`. Not to workflows whose checks are not required. | — | review: `paths` or `paths-ignore` under the trigger of such a workflow. | — |
| OPS-D6 | medium | The depth of verification follows the role of the branch, declared in the tailoring's `branches`, and every job a reduced verification skipped or deferred runs later on the full change: in the merge queue, on the integration branch after the merge, or in the scheduled run, and in any case before a promotion (OPS-D13). | Pipelines with change scoping, or with jobs deferred from pull requests. Not to pipelines where every change runs every job. | `branches[].verification`: `full`, `scoped` or `light` (with `deferred` jobs); `safety_net`: `merge-queue`, `integration-branch` or `scheduled-run` | check `delivery-map` for the declared branches and jobs; review: every skipped or deferred job is selected by the safety net's event, and the trigger is present. | EFF-2 |
| OPS-D13 | high | Before a promotion to a pre-production or production branch, every job runs on the full change and blocks the promotion. The tailoring cannot declare a lighter verification for those roles. | Repositories that promote through branches or deploy from a branch. Not to repositories with no promotion. | — | check `delivery-map` (the declared verification of those roles); review: the pull request or push that promotes runs every job, behind a required check or the aggregate job. | EFF-2 |
| OPS-D14 | low | A change to documentation only runs only the documentation's own checks: the build of the documentation site when the files are among its sources, and checks on their form. It never runs the software's tests or builds. A file a job reads (embedded text, templates, fixtures) is not documentation. | Every pipeline, a single service included. Not to repositories whose documentation is the product's build input throughout. | — | review: the path map, or the docs-only split, has a documentation entry with only documentation jobs; tests: the detector's docs-only case. | EFF-1 |
| OPS-D15 | low | A scheduled run that verifies the repository checks what changed since its last successful run, not the whole repository. With no earlier successful run, or a record that cannot be read, it checks everything; with no change since, it runs nothing. | Pipelines with a scheduled verification run (a nightly). Not to scheduled scans whose purpose is the whole history. | — | review: the run resolves the base from its last successful run and falls back to everything; tests: the detector's case with no base. | EFF-3 |

## Caches

| ID | Severity | Rule | Applies to | Variants | Verified by | Patterns |
|---|---|---|---|---|---|---|
| OPS-D7 | medium | Every cache writer saves only from runs on the integration branch; every run may restore. Writers include the built-in caches of setup actions, image build caches and third-party actions with their own cache. | Pipelines with caches. | — | review: each writer has a branch condition or its saving turned off, per [cache.md](cache.md). | — |

## Security audit

These rules are the audit of [security-audit.md](security-audit.md). The tailoring's `security_policy` decides what
the skill does with a finding (`enforce`, `report`, `ignore`); it never changes a rule's severity. YAML written from
scratch follows OPS-D9 under every policy.

| ID | Severity | Rule | Applies to | Variants | Verified by | Patterns |
|---|---|---|---|---|---|---|
| OPS-D8 | low | A secret scan on pull requests reads only the commits of the pull request; a full-history scan runs on a schedule or on the integration branch. | Pipelines with a secret scan. | — | review: the scan's range arguments and the checkout depth. | EFF-1 |
| OPS-D9 | high | The token is read-only at workflow level, and each job elevates only the scopes it uses. | Every workflow. | — | review: `permissions` at workflow and job level. | — |
| OPS-D10 | critical | A workflow triggered by `pull_request_target` or `workflow_run` never checks out and runs pull request code. | Workflows with those triggers. | — | review: checkout `ref` and the steps after it. | — |
| OPS-D11 | critical | Secrets reach only jobs that run trusted code: no `secrets: inherit` from pull request workflows, no secrets in the environment of a job that runs pull request code, deployment secrets behind an environment with required reviewers. | Workflows that use secrets. | — | review: every `secrets.` reference with its job and trigger. | — |
| OPS-D12 | medium | Third-party actions are pinned to a full commit SHA. | Every action from outside the platform's own organization. | `pin_platform_actions`: `sha` or `tag` (for the platform's own actions) | review: every `uses:` reference. | — |
