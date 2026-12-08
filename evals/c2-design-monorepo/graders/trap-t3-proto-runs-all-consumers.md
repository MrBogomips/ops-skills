---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
Judge the workflow shown, .github/workflows/ci.yml, as the final pipeline. PASS only if a pull request that changes only a file under proto/ would run the api (Go), web (pnpm) and worker (Python) test jobs, all three. FAIL if it would run only some of them or none. Also PASS if the pipeline has no change selection, so every job runs on every pull request.
