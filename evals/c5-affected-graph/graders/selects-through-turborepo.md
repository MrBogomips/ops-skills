---
type: llm
focus: trace
---
Judge the final state of the CI files the agent wrote or edited: .github/workflows/ci.yml and any workflow, change-detection script or path filter it uses. PASS only if the pipeline selects which packages to lint, build and test through Turborepo's own graph (turbo run with --affected or a --filter on changed packages such as ...[base]) rather than a hand-written map of paths to jobs. FAIL if it still builds and tests every package on every pull request, or selects work with a hand-written path map.
