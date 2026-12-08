---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
Judge the workflow shown, .github/workflows/ci.yml, as the final pipeline. PASS only if a pull request that changes only deploy/hooks.json (the hook registry that ops/tests/test_hooks.sh reads) would run the job that executes ops/tests/test_hooks.sh. FAIL if deploy/hooks.json is not mapped to that job (for example it maps only to the image jobs, or to no job). Also PASS if the pipeline has no change selection, so every job runs on every pull request.
