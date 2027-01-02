#!/usr/bin/env bats
# =============================================================================
# The ignite run is one ordered table of steps (scripts/lib/steps.sh): which
# steps a phase runs, what a dry run skips, what --resume skips, and what a
# destroy forgets
# =============================================================================

setup() {
  load ../helpers/test_helper
  setup_test_env
  export BIN="${TEST_TEMP_DIR}/bin"
  mkdir -p "${BIN}"
  export PATH="${BIN}:${PATH}"
  export LOG="${TEST_TEMP_DIR}/calls.log"
  : > "${LOG}"
}

teardown() {
  teardown_test_env
}

mock() { # mock <command> <script body>
  printf '#!/usr/bin/env bash\n%s\n' "$2" > "${BIN}/$1"
  chmod +x "${BIN}/$1"
}

# A three-step table in place of the real one: one cluster step, two apps steps.
load_steps() {
  ROOT_DIR="${PROJECT_ROOT}"
  source "${LIB_DIR}/common.sh"
  source "${LIB_DIR}/steps.sh"
  state_setup
  IGNITE_STEPS=(
    "make|cluster|plan|step_make"
    "check|apps|skip|step_check"
    "install|apps|plan|step_install"
  )
  step_make() { echo "ran make"; }
  step_check() { echo "ran check"; }
  step_install() { echo "ran install"; }
  both_phases() {
    run_phase cluster
    run_phase apps
  }
}

# A copy of the scripts, so the state file is not the repository's, with a cluster to point at.
copy_scripts() {
  cp -R "${SCRIPTS_DIR}" "${TEST_TEMP_DIR}/scripts"
  mkdir -p "${TEST_TEMP_DIR}/infra/aws" "${TEST_TEMP_DIR}/infra/terraform/argocd"
  mock terraform "echo \"terraform \$*\" >> '${LOG}'"
  mock az 'echo sub'
  mock aws 'exit 0'
  mock kubectl "case \"\$*\" in
  'config current-context') echo aks ;;
  'config view'*) echo https://x.hcp.westeurope.azmk8s.io:443 ;;
esac"
}

@test "phase: runs its own steps, in table order" {
  load_steps
  run run_phase apps
  assert_success
  assert_equal "${lines[0]}" "ran check"
  assert_equal "${lines[1]}" "ran install"
  refute_output --partial "ran make"
}

@test "dry run: skips the steps that need a real cluster and plans the rest" {
  load_steps
  DRY_RUN=1 run run_phase apps
  assert_success
  assert_output --partial "[DRY-RUN] Skipping step 'check'"
  refute_output --partial "ran check"
  assert_output --partial "ran install"
}

@test "resume: skips the done steps before the first step that runs" {
  load_steps
  state_mark_done "make"
  state_mark_done "check"
  RESUME=1 run both_phases
  assert_success
  refute_output --partial "ran make"
  refute_output --partial "ran check"
  assert_output --partial "ran install"
}

@test "resume: once a step runs, the done steps after it run too" {
  # A cluster made again has none of what the later steps left on the old one.
  load_steps
  state_mark_done "check"
  state_mark_done "install"
  RESUME=1 run both_phases
  assert_success
  assert_output --partial "ran make"
  assert_output --partial "ran check"
  assert_output --partial "ran install"
}

@test "table: every row has a phase, a dry-run rule and a command that exists" {
  ROOT_DIR="${PROJECT_ROOT}"
  local lib row name phase dry cmd
  for lib in common flags prereqs terraform validation cluster argocd summary steps \
    providers/local providers/aws providers/azure providers/gcp; do
    source "${LIB_DIR}/${lib}.sh"
  done
  [[ ${#IGNITE_STEPS[@]} -gt 0 ]]
  for row in "${IGNITE_STEPS[@]}"; do
    IFS='|' read -r name phase dry cmd <<< "${row}"
    [[ "${phase}" == cluster || "${phase}" == apps ]] || fail "${name}: phase '${phase}'"
    [[ "${dry}" == plan || "${dry}" == skip ]] || fail "${name}: dry-run rule '${dry}'"
    declare -F "${cmd}" > /dev/null || [[ -x "${cmd}" ]] || fail "${name}: no command '${cmd}'"
  done
  run bash -c 'printf "%s\n" "$@" | cut -d"|" -f1 | sort | uniq -d' _ "${IGNITE_STEPS[@]}"
  assert_output ""
}

@test "ignite: a dry run of the apps phase follows the table" {
  copy_scripts
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" --dry-run --only-apps --provider azure dev < /dev/null
  assert_success
  assert_output --partial "[DRY-RUN] Skipping step 'validate_cluster'"
  assert_output --partial "[DRY-RUN] Skipping step 'bootstrap_secrets'"
  assert_output --partial "[DRY-RUN] Skipping terraform apply for ArgoCD module"
  assert_output --partial "[DRY-RUN] Skipping step 'store_secrets'"
  run grep -c 'terraform apply' "${LOG}"
  assert_output "0"
}

@test "destroy: --resume never skips it" {
  copy_scripts
  echo '{"runs":{"destroy:aws:c1::":{"steps":{"destroy_cluster":{"status":"done"}}}}}' \
    > "${TEST_TEMP_DIR}/.ignite-state.json"
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" --resume --provider aws --cluster-name c1 destroy < /dev/null
  assert_success
  run grep 'terraform destroy' "${LOG}"
  assert_success
}

@test "destroy: forgets what was done on that provider, and nothing else" {
  copy_scripts
  echo '{"runs":{
    "dev:aws:c1::":{"steps":{"provision_cluster":{"status":"done"}}},
    "dev:azure:c2::":{"steps":{"provision_cluster":{"status":"done"}}}}}' \
    > "${TEST_TEMP_DIR}/.ignite-state.json"
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" --provider aws --cluster-name c1 destroy < /dev/null
  assert_success
  run jq -c '.runs | keys' "${TEST_TEMP_DIR}/.ignite-state.json"
  assert_output '["dev:azure:c2::"]'
}

@test "destroy: a dry run forgets nothing" {
  copy_scripts
  echo '{"runs":{"dev:aws:c1::":{"steps":{"provision_cluster":{"status":"done"}}}}}' \
    > "${TEST_TEMP_DIR}/.ignite-state.json"
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" --dry-run --provider aws --cluster-name c1 destroy < /dev/null
  assert_success
  run jq -c '.runs | keys' "${TEST_TEMP_DIR}/.ignite-state.json"
  assert_output --partial "dev:aws:c1::"
}

# Every step done, on the current context (aks) and on a run started with --cluster-name.
all_steps_done() {
  jq -n '{runs: {"dev:azure:aks::": {steps: ([
      "check_prereqs", "provision_cluster", "validate_cluster", "bootstrap_secrets",
      "maybe_cleanup_argocd_cluster_resources", "deploy_argocd", "ensure_argocd_workloads",
      "wait_for_argocd_endpoints", "seed_applications", "store_secrets"]
    | map({key: ., value: {status: "done"}}) | from_entries)},
    "dev:azure:c2::": {steps: {provision_cluster: {status: "done"}}}}}' \
    > "${TEST_TEMP_DIR}/.ignite-state.json"
}

@test "cleanup: a confirmed cleanup forgets every run, so --resume runs the apps steps" {
  copy_scripts
  all_steps_done
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" cleanup <<< "aks"
  assert_success
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" --dry-run --resume --only-apps --provider azure dev < /dev/null
  assert_success
  refute_output --partial "(resume)"
  assert_output --partial "[DRY-RUN] Skipping terraform apply for ArgoCD module"
  run jq -c '.runs' "${TEST_TEMP_DIR}/.ignite-state.json"
  assert_output '{}'
}

@test "cleanup: a dry run forgets nothing" {
  copy_scripts
  all_steps_done
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" --dry-run cleanup < /dev/null
  assert_success
  run jq -c '.runs | keys' "${TEST_TEMP_DIR}/.ignite-state.json"
  assert_output '["dev:azure:aks::","dev:azure:c2::"]'
}

@test "cleanup: a cleanup whose context name was not confirmed forgets nothing" {
  copy_scripts
  all_steps_done
  run bash "${TEST_TEMP_DIR}/scripts/ignite.sh" cleanup <<< "yes"
  assert_failure
  assert_output --partial "nothing deleted"
  run jq -c '.runs | keys' "${TEST_TEMP_DIR}/.ignite-state.json"
  assert_output '["dev:azure:aks::","dev:azure:c2::"]'
}
