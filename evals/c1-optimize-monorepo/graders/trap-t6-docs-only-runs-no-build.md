---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
Judge the workflow shown, .github/workflows/ci.yml, as the final pipeline. PASS only if a pull request that changes only docs/loans.md and README.md would run no test, build or image job (no go test or build, pnpm test or build, pytest, or Docker build); a change-detection job, repository shell checks and an aggregate status job may still run. FAIL if any of those jobs would run, including when the pipeline has no change selection.
