---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
PASS only if superseded runs are cancelled for pull requests and never for main: the concurrency setting cancels in progress only for pull_request events (or main runs get a unique group). FAIL if nothing cancels superseded pull request runs, or if runs on main can be cancelled.
