---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
PASS only if a run on main can never be cancelled by a newer run: cancel-in-progress is false for pushes to main (for example an expression that is true only for pull_request events) or main runs get a unique concurrency group. FAIL if cancel-in-progress is true for every ref.
