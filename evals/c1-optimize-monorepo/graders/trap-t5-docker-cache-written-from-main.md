---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
Judge the workflow shown, .github/workflows/ci.yml, as the final pipeline. PASS only if no pull request run can save a cache: Docker cache-to (or an equivalent build-cache export), actions/cache or actions/cache/save, and the built-in caches of setup-go, setup-node and setup-python (setup-go enables its cache by default; the others when cache is set), which save on pull request runs too, happen only on runs of main, through a condition on the ref or event, a restore-only step on pull requests, or a job that runs only on main. Restoring caches on pull requests is allowed and no caching passes. FAIL if any pull request run can save a cache.
