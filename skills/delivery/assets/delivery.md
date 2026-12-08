---
security_policy: report
cost_context: "private repository, hosted runners, monthly minutes budget"
required_checks: [ci-passed]
platforms: [github-actions]
integration_branch: main
pin_platform_actions: tag
gates:
  - {id: build-and-test, stage: build, blocking: true, rules: []}
paths: []
---

# delivery

How this project's delivery pipeline is tailored. Written by the `delivery` skill; the keys above are read by
scripts. The values shown are examples: keep only keys whose value is known, and leave the others out. Meaning of
each key: the skill's `references/configuration.md`.

## Notes

Project rules on the pipeline that the keys do not hold.
