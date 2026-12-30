---
description: Run promtool tests for Prometheus recording/alerting rules
agent: fast
---
Run the Prometheus rule tests the way the gate does:

```bash
pre-commit run promtool-test-rules --hook-stage pre-push --all-files
```

The hook in `.pre-commit-config.yaml` pins the Prometheus image and lists the test files.
