# Survey of an existing pipeline

The survey describes the pipeline as it is, with evidence, and judges nothing: no findings, no severities, no
"should". It is the starting point for the tailoring file and for a review. Every reference is `path:line`.

## Header

```markdown
# Pipeline survey

Commit: <git rev-parse HEAD> · Date: <YYYY-MM-DD> · Integration branch: <name>
Coverage: <files read in full> read in full; <sampled files> sampled; <not read, with the reason>
```

Branch rules come from `gh api`. When `gh` is missing or lacks the rights, write "not read" in the coverage line and
in the rows that depend on them.

## Sections and rows

Fixed sections, in this order. A section with nothing to show says "none found" with what was searched.

### Workflows

| Workflow | Triggers | Workflow-level filters | Permissions | Concurrency |
|---|---|---|---|---|

One row per file under the CI folder. Triggers with their branch and path filters as written.

### Jobs

| Job | Where | Runs on | Needs | Condition | Timeout | Continues on error |
|---|---|---|---|---|---|---|

One row per job, `Where` is the job's `path:line`.

### Blocking checks

| Check | Source | Produced by | Blocking |
|---|---|---|---|

The required checks of the integration branch's rules, the aggregate job if any, and any job whose failure stops the
merge. `Source` is the branch rule, the aggregate's `needs` or "not read".

### Secrets and tokens

| Secret or scope | Where | Job | Events that reach it |
|---|---|---|---|

Every `secrets.` reference, `secrets: inherit`, environment with secrets, and every write scope granted.

### Caches

| Writer | Where | Saved from |
|---|---|---|

Explicit cache steps, setup actions with a built-in cache, image build cache exports, third-party actions with a
cache of their own. `Saved from` is the condition as written, or "every run".

### Change scoping

| Mechanism | Where | What it selects |
|---|---|---|

A change detector, an affected-graph command, workflow-level path filters, or "none: every change runs everything".

### Branches and scheduled runs

| Branch or schedule | Trigger | Where | What runs |
|---|---|---|---|

The branches pull requests target or deployments start from, with the jobs each runs, and every `schedule` trigger
with what it runs and against which base ("the whole repository" when it diffs against nothing).

### Third-party actions

| Action | Reference | Where |
|---|---|---|

`Reference` as written: tag, branch or commit SHA.

## What the survey proposes

The survey may end with a proposed tailoring file (gates and path map as the pipeline is today, plus the values the
repository shows). It is a diff: it is written only after the person agrees.
