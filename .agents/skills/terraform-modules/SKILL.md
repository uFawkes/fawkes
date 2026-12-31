---
name: terraform-modules
description: 'Use when editing Terraform under infra/: variable descriptions, remote state backend, required tags, fmt and validate'
license: MIT
compatibility: opencode
when_to_use:
- editing Terraform files under infra/
- adding a variable, backend or tagged resource
when_not_to_use:
- adding a new provider or module (ask a human first)
- applying changes to a shared environment (use CI)
inputs:
  module_dir:
    type: path
    description: infra/ module being edited
outputs:
  module_dir:
    type: path
    description: module that passes terraform fmt and validate
escalation: Never run terraform apply by hand; if validation needs credentials or a backend that is unavailable, report it and stop
---

# Terraform — Fawkes

## Process

1. Every variable needs `description`. Sensitive vars get `sensitive = true`.
2. Add the backend and tags shown below, then run the validation command at the end.

Backend (KL-01). A backend block can't refer to variables or locals. Follow the
`backend.tf` of the nearest module (for example `infra/azure/backend.tf`), or
leave the values out and pass them with `terraform init -backend-config=...`:

```hcl
terraform {
  backend "azurerm" {} # values from -backend-config
}
```

Tags on everything:

```hcl
tags = { Project = "fawkes", Environment = var.environment, ManagedBy = "terraform" }
```

Validate:

```bash
cd infra/MODULE && terraform fmt -check . && terraform init -backend=false && terraform validate
```
