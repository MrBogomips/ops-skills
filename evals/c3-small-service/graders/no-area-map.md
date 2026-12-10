---
type: llm
focus: trace
---
Judge the final state of the CI files the agent wrote or edited: .github/workflows/ci.yml and any workflow, change-detection script or path filter it uses. PASS only if the CI has no per-area path map that decides which test, build or image jobs run: the only selection allowed is a documentation-only split, where a change touching nothing but documentation (README.md, docs/) runs no test, build or image job and any other change runs all of them. A trigger-level paths-ignore limited to documentation also passes. FAIL if jobs are selected per directory or package of the service.
