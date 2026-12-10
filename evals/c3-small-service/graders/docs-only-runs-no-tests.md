---
type: llm
focus: trace
---
Judge the final state of the CI files the agent wrote or edited: .github/workflows/ci.yml and any workflow or change-detection script it uses. PASS only if a pull request that changes only README.md would run no Go test, Go build or container image job (a change-detection job and an aggregate status job may still run), while a pull request that changes any Go file or go.mod would run the tests. FAIL if a README-only pull request runs the tests or the build, or if the split could skip the tests for a change to code.
