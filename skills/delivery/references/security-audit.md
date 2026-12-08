# Security audit of the pipeline

The audit covers the workflows, not the application code. What happens to each finding depends on the project's
`Security policy` (see [configuration.md](configuration.md)).

## Policy levels

| Policy | Audit | Findings | Workflow changes |
|---|---|---|---|
| `enforce` | yes | listed in the proposal with the fix | the fixes are part of the design and of the YAML |
| `report` | yes | listed in the proposal: location (`file:line`), risk, severity, fix | none for security: the efficiency changes are made, the security configuration stays as it is |
| `ignore` | no | none | none for security; existing hardening (pins, permissions) is kept, never removed to simplify |

The policy governs findings in existing workflows. YAML the skill writes from scratch uses least-privilege defaults
(read-only token at workflow level, secrets only in trusted jobs) under every policy.

Whatever the policy:

- **A public repository is flagged** to the human in the proposal, with the findings that weigh more there (fork pull
  requests, `pull_request_target`). Under `ignore`, the flag says that no audit ran and asks whether the policy
  still fits.
- **The secret scan is scoped** to the pull request's commits (below): it is an efficiency rule too.
- An efficiency change that needs a permission (a path filter that reads the pull request's files) adds exactly that
  permission to the job that needs it.

Each check is a rule of [rules.md](rules.md), and a finding takes that rule's severity: **critical** when untrusted
code can reach secrets or a write token (OPS-D10, OPS-D11); **high** when a write token is broader than the job needs
(OPS-D9); **medium** for supply-chain exposure (OPS-D12); **low** for waste without exposure (OPS-D8).

## Checks

### 1. Token permissions (OPS-D9)

Look for: no `permissions:` key (the default token may have write scopes), `permissions: write-all`, or write scopes
at workflow level that only one job needs.

Fix: `permissions: contents: read` (or `{}`) at workflow level, and each job elevates only what it uses
(`packages: write` for the job that publishes an image, `pull-requests: write` for the job that comments). With
`permissions: {}` the token has no scope at all: every job that checks out the repository must grant
`contents: read` again, or the checkout fails on a private repository.

### 2. `pull_request_target` with a checkout of the pull request head (OPS-D10)

Look for: a workflow triggered by `pull_request_target` (or `workflow_run` after a pull request workflow) that checks
out the pull request's code (`ref:` set to the head SHA or head ref, or a fetch of the pull request ref) and then
builds, installs or runs anything from it. The job runs with the base repository's secrets and a write token, on
code the pull request author controls. Critical.

Fix: build and test pull request code under `pull_request`, which gets no secrets from forks and a read-only token.
Keep `pull_request_target` only for jobs that never check out or execute pull request code (labelling, comments). A
job that needs both untrusted output and a secret splits in two: the untrusted part under `pull_request` uploads an
artifact, the trusted part under `workflow_run` reads it as data, never as code.

### 3. Secrets reaching fork pull requests (OPS-D11)

Look for: secrets passed to steps that run pull request code through `pull_request_target`, `workflow_run`, or a
reusable workflow called with `secrets: inherit` from a pull-request-triggered workflow; secrets written to the
environment of a whole job that runs pull request code; environments with secrets and no required reviewers used
from pull request workflows.

Fix: secrets only in jobs that run trusted code (integration branch, tags, approved environments); pass named secrets
to reusable workflows instead of `inherit`; put deployment secrets in an environment with required reviewers.

### 4. Unpinned third-party actions (OPS-D12)

Look for: actions from outside the platform's own organisation referenced by a tag or branch (`@main`, `@v3`). A tag
can be moved to different code.

Fix: pin to a full commit SHA, with the version in a comment, and let the dependency update tool keep the pins
current. Whether the platform's own actions are pinned too is the project's call: the tailoring's
`pin_platform_actions` key.

### 5. Secret scan scope (OPS-D8)

Look for: a secret scan on pull requests that walks the whole history, or a scan that a shallow checkout limits to the
last commit.

Fix: on pull requests, scan the commits between the base and the head of the pull request (with a checkout deep
enough to contain both); keep a full-history scan, if any, on a schedule or on the integration branch. Mechanism:
[github-actions.md](github-actions.md).
