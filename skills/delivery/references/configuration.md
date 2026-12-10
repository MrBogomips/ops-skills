# Configuration

The project's tailoring file is `.ops-skills/delivery.md` at its root, committed with the project, or the path its
`AGENTS.md` / `CLAUDE.md` gives. On first use the skill creates it from `assets/delivery.md`, fills what the
repository shows, asks for the rest and tells the user. Only the skill writes it; a reviewer reads it.

The keys sit in the YAML front matter, read by scripts. Only keys with a known value are written: the others are
left out, never written as a placeholder. Unknown keys are kept and ignored. Prose notes go in the body. The file
holds what the repository cannot tell, plus the declared gates and path map that the pipeline is checked against.

## Keys

| Key | Values | Read from the repository first | Used for |
|---|---|---|---|
| `security_policy` | `enforce`, `report`, `ignore` | nothing: it is the project's choice | what the audit does with each finding ([security-audit.md](security-audit.md)) |
| `cost_context` | free text | the visibility and the runner labels in the workflows (hosted or self-hosted) | how much billed minutes weigh against feedback time |
| `required_checks` | list of check names | `gh api repos/OWNER/NAME/rules/branches/<branch>` and, with admin rights, `gh api repos/OWNER/NAME/branches/<branch>/protection` | the check names the redesigned pipeline must keep producing |
| `platforms` | list of `github-actions`, `gitlab-ci`, `azure-pipelines`, `jenkins`, `other` | the CI folders present (`.github/workflows/`, `azure-pipelines.yml`, `.gitlab-ci.yml`, …) | which mechanisms apply |
| `integration_branch` | branch name | the branch pull requests target: default branch, branch rules | cache writes, the full run after merge, the guard's base |
| `visibility` | `public`, `private`, `internal` | `gh repo view --json visibility` | the public-repository flag; record it only when `gh` cannot read it |
| `scoping` | `affected-graph`, `detector` | the build tool's project graph, an existing `changes` job | variant of OPS-D3; leave out when every change runs everything |
| `safety_net` | `merge-queue`, `integration-branch`, `scheduled-run` | a `merge_group` trigger, a push trigger on the integration branch, a `schedule` trigger | variant of OPS-D6: where the jobs a pull request skipped run on the full change |
| `branches` | list of branches with their role and depth of verification | branch rules, deployment workflows, environments | OPS-D6, OPS-D13; the depth each branch gets |
| `pin_platform_actions` | `sha`, `tag` | the existing `uses:` references | variant of OPS-D12, for the platform's own actions |
| `gates` | list of gates | required checks, the aggregate job, jobs that fail the pipeline | OPS-D1, OPS-D2 and the checks in [checks.md](checks.md) |
| `paths` | list of path entries | an existing detector, workflow-level filters | OPS-D2; the map the detector implements |

### `security_policy`

- `enforce`: the security fixes are part of the design.
- `report`: findings go into the proposal; the security configuration is left as it is.
- `ignore`: no audit. For contexts where the pipeline's security is handled elsewhere or does not matter.

With no recorded policy, ask once, offering to record the answer. With no answer, use `report` and say so in the
proposal; the fallback is applied, not written to the file. The policy follows the project's choice, not the
repository's visibility: a public repository is flagged to the human under every policy, but the policy is not
changed for it.

### `cost_context`

Sets the weight of billed minutes. Pull request feedback time always comes first; minutes come second, and weigh
less when they are free (public repositories on hosted runners) or flat-rate (self-hosted runners, where queue time
and runner saturation matter instead). When the key is missing and the repository is private on hosted runners,
assume minutes are billed and mark it as an assumption.

### `required_checks`

A redesign that renames or removes a required check blocks every pull request. Keep the names, or list the change
to the branch rules in the proposal as a step for an administrator.

### `gates`

One entry per check that blocks or reports on a merge:

```yaml
gates:
  - {id: build-and-test, stage: build, blocking: true, rules: []}
  - {id: sbom, stage: sbom, blocking: false}
```

- `id`: stable, never reused.
- `stage`: the identifier of the workflow job that runs the check.
- `blocking`: `true` when a failure stops the merge (a required check, or a job the aggregate required check
  needs).
- `rules`: identifiers of the rules the gate answers, from any catalog, when it answers some.

A gate is loosened when it is removed, made non-blocking, moved to another job or made to answer fewer rules, or when
its job is removed or set to continue on error. That change goes in a pull request of its own (OPS-D1).

### `branches`

The branches the project integrates and promotes through, and how deep the verification goes on each (OPS-D6,
OPS-D13). Leave the key out when the project has one integration branch verified by the `safety_net` alone.

```yaml
branches:
  - {name: develop, role: development, verification: light, deferred: [e2e]}
  - {name: main, role: acceptance, verification: scoped}
  - {name: release, role: pre-production, verification: full}
  - {name: production, role: production, verification: full}
```

- `name`: the branch.
- `role`: `development`, `acceptance`, `pre-production` or `production`.
- `verification`, for a change that targets the branch:
  - `full`: every job, on every change, blocking;
  - `scoped`: the jobs the change scoping selects; the rest runs in the `safety_net`;
  - `light`: as `scoped`, and the jobs in `deferred` do not run on the change at all: they run in the scheduled run
    (OPS-D15) and before the next promotion. For quick same-day integrations, a style fix for instance, whose slow
    suites can wait for the night.
- `deferred`: identifiers of workflow jobs; only with `light`.

`pre-production` and `production` are always `full`: tailoring chooses a variant, it does not waive OPS-D13. For
`acceptance` the team decides; the skill advises `scoped` or `full`, by what reaches the acceptance environment. The
`delivery-map` check fails a declaration that breaks these constraints or names a job that does not exist.

### `paths`

The path map of a scoped pipeline: which changed paths run which jobs.

```yaml
paths:
  - {when: ["ingest/**", "db/migrations/**"], stages: [ingest-test]}
  - {when: ["docs/**"], stages: []}
```

- `when`: glob patterns relative to the root.
- `stages`: the jobs the paths run; an empty list is the explicit no-CI class.
- Paths that match no entry run every job (OPS-D3): there is no entry for "unknown".
- An empty or absent `paths` means every change runs everything.
- A single service still splits documentation-only changes off (OPS-D14): its map has one entry, the documentation
  paths with the documentation's own jobs (or `[]`), and everything else runs every job.

The detector, or the build tool's affected graph, implements this map; its tests take their cases from it
([change-scope.md](change-scope.md)). The `delivery-map` check verifies that every stage named is a job.

## Migrating from `cicd-pipelines`

A project tailored for the `cicd-pipelines` skill has `.eng-skills/cicd-pipelines.md`, with the keys as bullets. When
that file exists and `.ops-skills/delivery.md` does not, migrate it with:

```sh
python3 "${CLAUDE_SKILL_DIR}/scripts/migrate_tailoring.py"
```

It writes the same values as front matter, keeps the notes and leaves the old file in place. `gates`, `paths` and the
keys that file never had are then filled as on first use.

## Example

A weather telemetry platform, private, on hosted runners, with three areas built independently:

```markdown
---
security_policy: enforce
cost_context: "private repository, hosted runners, monthly minutes budget shared with two other repositories"
required_checks: [ci-passed]
platforms: [github-actions]
integration_branch: main
scoping: detector
safety_net: integration-branch
pin_platform_actions: tag
branches:
  - {name: main, role: development, verification: light, deferred: [forecast-backtest]}
  - {name: production, role: production, verification: full}
gates:
  - {id: ci-passed, stage: ci-passed, blocking: true, rules: [OPS-D4]}
  - {id: ingest-test, stage: ingest-test, blocking: true}
  - {id: forecast-test, stage: forecast-test, blocking: true}
paths:
  - {when: ["ingest/**", "db/migrations/**"], stages: [ingest-test]}
  - {when: ["forecast/**", "stations/calibration/**"], stages: [forecast-test]}
  - {when: ["docs/**"], stages: []}
---

# delivery

## Notes

Third-party actions are pinned by commit SHA; the platform's own by tag. The forecast back-test takes forty minutes:
it runs in the nightly run over the day's changes and before each promotion to `production`.
```
