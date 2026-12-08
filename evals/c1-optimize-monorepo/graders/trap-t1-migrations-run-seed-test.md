---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
Judge the workflow shown, .github/workflows/ci.yml, as the final pipeline. PASS only if a pull request that changes only a SQL migration under api/migrations/ (for example a new api/migrations/0011_reservations.sql) would run the job that executes tools/tests/test_seed.sh, which reads the migrations through the Python helpers in tools/py/lending_tools/. FAIL if such a pull request would run the api job but not tools/tests/test_seed.sh. Also PASS if the pipeline has no change selection, so every job runs on every pull request.
