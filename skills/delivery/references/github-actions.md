# GitHub Actions mechanisms

Mechanisms only. Action versions are not pinned here: `<ref>` stands for the version or commit SHA the project uses.
Check details that change between releases (inputs, defaults, event payload fields) in the official documentation
at the time of use.

## Concurrency per event

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}
```

- `pull_request`: grouped by pull request number; a new push cancels the superseded run.
- `push` to the integration branch, `schedule`, tags: grouped by ref and never cancelled mid-publication. A group
  still holds one pending run: a newer pending run replaces an older pending one even when cancel-in-progress is
  false, so intermediate merge commits can be skipped. When every merge commit must run, group pushes per SHA
  (`github.sha` in place of `github.ref`).
- `merge_group`: each queue entry has its own ref, so entries do not cancel each other; the queue manages them.

## Diff base per event

| Event | Base | Head |
|---|---|---|
| `pull_request` | `github.event.pull_request.base.sha` | `github.event.pull_request.head.sha` |
| `merge_group` | run everything: the queue is the full run before the merge | |
| `push` | run everything (`github.event.before` is all zeros for a new branch), less the jobs a `light` branch defers | |
| `schedule` | head of the workflow's last successful scheduled run (see "Incremental scheduled run") | `github.sha` |
| `pull_request` to a `pre-production` or `production` branch | run everything: a promotion is verified in full | |

The checkout must contain both commits: `fetch-depth: 0`, or a shallow checkout plus `git fetch` of the base SHA.
A detector that cannot resolve the base runs everything.

## The `changes` job

The detector writes its outputs to `$GITHUB_OUTPUT`; scoped jobs read them in `if:`:

```yaml
changes:
  runs-on: ubuntu-latest
  outputs:
    jobs: ${{ steps.detect.outputs.jobs }}
  steps:
    - uses: actions/checkout@<ref>
      with: { fetch-depth: 0 }
    - run: python3 -m unittest discover .github/scripts
    - id: detect
      run: |
        jobs=$(python3 .github/scripts/changes.py "$BASE" "$HEAD")
        test -n "$jobs"
        echo "jobs=$jobs" >> "$GITHUB_OUTPUT"
      env:
        BASE: ${{ github.event.pull_request.base.sha }}
        HEAD: ${{ github.event.pull_request.head.sha }}
forecast-test:
  needs: changes
  if: contains(format(' {0} ', needs.changes.outputs.jobs), ' forecast-test ')
```

The padded `format` keeps one job name from matching inside another. On `push` and `merge_group`, `BASE` and
`HEAD` are empty and the detector runs everything. A single service uses the same job for the documentation split
(OPS-D14): the detector answers the documentation jobs (or `none`) for a docs-only change and every job otherwise.

Assign the detector's output to a variable before writing it: `echo "jobs=$(...)"` exits 0 even when the command
inside fails, and a crashed detector would then select nothing. The assignment fails the step under the default
`bash -e` shell, `test -n` catches an empty answer, and the detector prints `none` when a change selects no job, so
"nothing to run" and "crashed" never look alike. A failed `changes` job fails the aggregate check below.

## Jobs deferred on a `light` branch

A job a `light` branch defers (OPS-D6) is skipped on that branch's pull requests and pushes, and runs everywhere
else: the schedule, the promotions, the other branches. With `develop` as the `light` branch:

```yaml
e2e:
  needs: changes
  if: >-
    github.event_name == 'schedule' ||
    (github.event_name == 'pull_request' && github.base_ref != 'develop') ||
    (github.event_name == 'push' && github.ref_name != 'develop')
```

Accept its skip in the aggregate check only on events for the `light` branch: a skipped `e2e` on a promotion fails
the check (OPS-D13). With a merge queue on the `light` branch, read the queue's base branch from the `merge_group`
payload, as the platform's documentation gives it.

## Incremental scheduled run

The scheduled run diffs against the head of its own last successful scheduled run (OPS-D15):

```yaml
on:
  schedule:
    - cron: "0 2 * * *"
permissions:
  contents: read
  actions: read          # to list the workflow's earlier runs
jobs:
  changes:
    runs-on: ubuntu-latest
    outputs:
      jobs: ${{ steps.detect.outputs.jobs }}
    steps:
      - uses: actions/checkout@<ref>
        with: { fetch-depth: 0 }
      - id: detect
        env:
          GH_TOKEN: ${{ github.token }}
          WORKFLOW: ${{ github.workflow }}
        run: |
          base=$(gh run list --workflow "$WORKFLOW" --event schedule --status success --limit 1 \
                   --json headSha --jq '.[0].headSha // ""') || base=""
          if [ "$base" = "$GITHUB_SHA" ]; then
            echo "jobs=none" >> "$GITHUB_OUTPUT"; echo "::notice::no change since the last successful run"; exit 0
          fi
          git cat-file -e "$base^{commit}" 2>/dev/null || base=""   # unreachable base: run everything
          jobs=$(python3 .github/scripts/changes.py "$base" "$GITHUB_SHA")
          test -n "$jobs"
          echo "jobs=$jobs" >> "$GITHUB_OUTPUT"
```

An empty `base` gives the detector one ref, and it runs everything. A failed run is not `success`, so the next run
diffs from the last good one. The schedule runs on the default branch only; for a `light` branch that is not the
default, trigger the run with `workflow_dispatch` on that branch from a scheduled job, and filter the run list by
branch.

## Aggregate required check

One job is the required check. It runs whatever happened upstream, accepts `skipped` only for the path-selected
jobs, and only when `changes` succeeded:

```yaml
ci-passed:
  if: always()
  needs: [changes, lint, ingest-test, forecast-test, qa-check, dashboard-test]
  runs-on: ubuntu-latest
  steps:
    - env:
        NEEDS: ${{ toJSON(needs) }}
        PATH_SELECTED: '["ingest-test", "forecast-test", "qa-check", "dashboard-test"]'
      run: |
        jq -en --argjson needs "$NEEDS" --argjson sel "$PATH_SELECTED" '
          $needs.changes.result == "success" and
          ($needs | to_entries | all(.value.result == "success"
            or (.value.result == "skipped" and (.key as $k | $sel | index($k) != null))))'
```

`cancelled` and `failure` fail the check, and so does a skip of a job that is not path-selected (a skipped `lint`
means something upstream broke). `needs` must list every job of the workflow, including the upstream jobs the
path-selected ones depend on (a build whose output a test consumes): a job missing from `needs` can fail without
failing the check.

## No workflow-level `paths:` on a required check

`on.pull_request.paths` or `paths-ignore` on the workflow that produces a required check leaves the check pending
when the workflow does not start, and the pull request cannot merge. Select jobs inside the workflow with the
`changes` job instead. Workflow-level path filters are fine for workflows whose checks are not required.

## Permissions for path filters

Under an explicit `permissions:` block, a path-filter action that lists the pull request's files through the API needs
`pull-requests: read` on the `changes` job. A detector that diffs with git needs only `contents: read` and a deep
enough checkout.

## Cache writes from the integration branch

Branch condition for save steps and `cache-to`:

```yaml
if: github.event_name == 'push' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch)
```

Use the branch name literally when the integration branch is not the default branch. Keep the `push` trigger on the
integration branch even with a merge queue: it is the only run that saves. Writers to cover and the restore/save
split: [cache.md](cache.md).

## Secret scan on pull requests

Scan only the pull request's commits, passing the range from the diff-base table:

- Gitleaks: `--log-opts="<base>..<head>"` on its git scan command.
- TruffleHog: `--since-commit <base>` with `--branch <head>` on its git scan.

Check the flag names against the scanner's current documentation. On `push` to the integration branch, scan the
pushed range (`github.event.before..github.sha`); keep full-history scans for a schedule.

## Merge queue

Add the `merge_group` trigger to every workflow that produces a required check, or the queue waits on a check that
never reports:

```yaml
on:
  pull_request:
  merge_group:
    types: [checks_requested]
```

The detector selects everything on `merge_group`, so the queue is the full run that catches scope misses before the
merge (EFF-5); without a merge queue, the full run on `push` to the integration branch catches them after it. Keep the
`push` trigger on the integration branch beside `merge_group`: queue runs restore caches but never save them, since
they do not run on the integration branch.
