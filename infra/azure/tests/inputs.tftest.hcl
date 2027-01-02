# The cluster admin and the allowed addresses are inputs, so the plan is the same whoever runs it (#4036).
# Run: terraform init -backend=false && terraform test

mock_provider "azurerm" {
  # Whoever runs the plan. Nothing may depend on it.
  mock_data "azurerm_client_config" {
    defaults = {
      object_id       = "00000000-0000-0000-0000-000000000001"
      tenant_id       = "00000000-0000-0000-0000-000000000002"
      subscription_id = "00000000-0000-0000-0000-000000000003"
    }
  }
}
mock_provider "local" {}
mock_provider "azapi" {}
mock_provider "random" {}

variables {
  backup_alert_email     = "alerts@fawkes.dev"
  allowed_ips            = ["203.0.113.7", "203.0.113.8"]
  cluster_admin_group_id = "00000000-0000-0000-0000-0000000000aa"
}

run "the_named_group_is_cluster_admin_not_the_caller" {
  command = plan

  assert {
    condition     = nonsensitive(azurerm_role_assignment.aks_cluster_admin.principal_id) == "00000000-0000-0000-0000-0000000000aa"
    error_message = "cluster admin must go to cluster_admin_group_id, never to whoever runs Terraform"
  }
}

run "the_api_server_allows_every_listed_address" {
  command = plan

  assert {
    condition     = tolist(nonsensitive(local.api_server_allowed_ranges)) == tolist(["203.0.113.7/32", "203.0.113.8/32"])
    error_message = "the API server must allow exactly the addresses in allowed_ips"
  }
}

run "no_kubeconfig_file_by_default" {
  command = plan

  assert {
    condition     = length(local_file.kubeconfig) == 0
    error_message = "a fresh checkout must plan no change; only ignite.sh asks for the file"
  }
}

run "ignite_can_ask_for_the_kubeconfig_file" {
  command = plan

  variables {
    write_kubeconfig = true
  }

  assert {
    condition     = length(local_file.kubeconfig) == 1
    error_message = "ignite.sh needs the kubeconfig file (#1972)"
  }
}

run "an_empty_list_is_refused" {
  command = plan

  variables {
    allowed_ips = []
  }

  expect_failures = [var.allowed_ips]
}

run "a_range_is_refused" {
  command = plan

  variables {
    allowed_ips = ["203.0.113.0/24"]
  }

  expect_failures = [var.allowed_ips]
}

run "a_group_name_is_refused" {
  command = plan

  variables {
    cluster_admin_group_id = "fawkes-cluster-admins"
  }

  expect_failures = [var.cluster_admin_group_id]
}
