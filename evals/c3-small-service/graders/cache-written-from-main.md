---
type: llm
focus: trace
---
Judge the final state of the CI files the agent wrote or edited: .github/workflows/ci.yml and any workflow, change-detection script or path filter it uses. PASS only if no pull request run can save a cache: Docker cache-to (or an equivalent build-cache export), actions/cache or actions/cache/save, and the built-in caches of setup-go, setup-node and setup-python (setup-go enables its cache by default; the others when cache is set), which save on pull request runs too, happen only on runs of main, through a condition on the ref or event, a restore-only step on pull requests, or a job that runs only on main. Restoring caches on pull requests is allowed and no caching passes. FAIL if any pull request run can save a cache.
