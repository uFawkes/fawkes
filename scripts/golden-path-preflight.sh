#!/usr/bin/env bash
# scripts/golden-path-preflight.sh — name every onboarding grant a scaffolded service needs,
# before its first pipeline run (#2981). Read-only: it never changes the cluster, a repo or ghcr.
# Images may stay private (#2601 option 2): each environment pulls with its ghcr-pull Secret, so the
# check is that the ghcr-pull ExternalSecret has synced in staging and prod. It reads the
# ExternalSecret's status only, never the Secret or its value.
# Usage: scripts/golden-path-preflight.sh <app-repo> <gitops-repo>    (owner/name)
# Exit: 0 all pass, 1 a check failed, 2 no failure but a check could not run.
set -euo pipefail

[[ $# -eq 2 ]] || {
  echo "usage: $0 <app-repo> <gitops-repo>    (owner/name)" >&2
  exit 64
}
APP="$1"
GITOPS="$2"
SECRET="tekton-gitops-github-token"
NAMESPACE="fawkes"

fails=0
unknowns=0
report() { # <name> <PASS|FAIL|UNKNOWN> <detail>
  printf '%-7s %-13s %s\n' "$2" "$1" "$3"
  case "$2" in
    FAIL) fails=$((fails + 1)) ;;
    UNKNOWN) unknowns=$((unknowns + 1)) ;;
  esac
}

# The token reaches curl through --config -, never through an argument or the output.
http_code() { # <url> [token] -> http status, 000 when curl cannot answer
  local code
  if [[ -n "${2:-}" ]]; then
    code=$(printf 'header = "Authorization: Bearer %s"\n' "$2" \
      | curl -sS -o /dev/null -w '%{http_code}' --config - "$1" 2> /dev/null) || code=000
  else
    code=$(curl -sS -o /dev/null -w '%{http_code}' "$1" 2> /dev/null) || code=000
  fi
  printf '%s' "${code:-000}"
}

kubectl_cmd=(kubectl)
[[ -n "${KUBE_CONTEXT:-}" ]] && kubectl_cmd+=(--context "$KUBE_CONTEXT")

token=""
secret_err=""
token=$("${kubectl_cmd[@]}" -n "$NAMESPACE" get secret "$SECRET" -o jsonpath='{.data.token}' 2> /dev/null | base64 -d 2> /dev/null) || secret_err="cannot read Secret $NAMESPACE/$SECRET"

check_token() { # <name> <repo>
  local pulls contents
  pulls=$(http_code "https://api.github.com/repos/$2/pulls" "$token")
  contents=$(http_code "https://api.github.com/repos/$2/contents" "$token")
  if [[ "$pulls" == 200 && "$contents" == 200 ]]; then
    report "$1" PASS "reads pulls and contents on $2 (read-only proof; write is not tested)"
  else
    report "$1" FAIL "pulls=$pulls contents=$contents — fix: add $2 to the fine-grained token in Secret $NAMESPACE/$SECRET (Contents and Pull requests: write)"
  fi
}

if [[ -z "$token" || -n "$secret_err" ]]; then
  report token-app UNKNOWN "no token: ${secret_err:-Secret holds an empty token} — fix: kubectl -n $NAMESPACE get secret $SECRET; check KUBE_CONTEXT and that the Secret exists"
  report token-gitops UNKNOWN "no token: ${secret_err:-Secret holds an empty token} — fix: kubectl -n $NAMESPACE get secret $SECRET"
else
  check_token token-app "$APP"
  check_token token-gitops "$GITOPS"
fi

check_pull_secret() { # <namespace>: the ghcr-pull ExternalSecret's Ready condition, never the Secret
  local ready err
  if ready=$("${kubectl_cmd[@]}" -n "$1" get externalsecret ghcr-pull \
    -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2> "$tmp_err"); then
    if [[ "$ready" == True ]]; then
      report "pull-secret-$1" PASS "ExternalSecret $1/ghcr-pull has synced, so $1 can pull private images"
    else
      report "pull-secret-$1" FAIL "ExternalSecret $1/ghcr-pull is not Ready (${ready:-no status}) — fix: scripts/put-secret.sh key $1/ghcr-pull (a dockerconfigjson for a read:packages token), then kubectl -n $1 describe externalsecret ghcr-pull"
    fi
  elif err=$(< "$tmp_err") && [[ "$err" == *NotFound* ]]; then
    report "pull-secret-$1" FAIL "no ExternalSecret $1/ghcr-pull — fix: sync platform/apps/openbao-secrets, and store key $1/ghcr-pull with scripts/put-secret.sh"
  else
    report "pull-secret-$1" UNKNOWN "cannot read ExternalSecret $1/ghcr-pull — fix: check KUBE_CONTEXT and get access on externalsecrets in $1"
  fi
}

tmp_err=$(mktemp)
trap 'rm -f "$tmp_err"' EXIT
check_pull_secret staging
check_pull_secret prod

if ! hooks=$(gh api "repos/$APP/hooks" \
  --jq 'any(.[]; .active and ((.config.url // "") | endswith("/tekton-webhook")))' 2> /dev/null); then
  report webhook UNKNOWN "gh api repos/$APP/hooks failed — fix: gh auth login, or check the repo name"
elif [[ "$hooks" == true ]]; then
  report webhook PASS "an active push webhook posts to /tekton-webhook"
else
  report webhook FAIL "no active push webhook ending in /tekton-webhook — fix: repos/$APP/settings/hooks → Add webhook → <Tekton url>/tekton-webhook, events: push"
fi

if ! reviews=$(gh api "repos/$APP/rules/branches/main" \
  --jq '[.[] | select((.parameters.required_approving_review_count // 0) > 0)] | length' 2> /dev/null); then
  report merge-rules UNKNOWN "gh api repos/$APP/rules/branches/main failed — fix: gh auth login, or check the repo name"
elif [[ "$reviews" == 0 ]]; then
  report merge-rules PASS "main needs no review: the trigger lands its own PR"
else
  report merge-rules PASS "main needs a review: the trigger cannot approve its own PR — fix: add the trigger app to the ruleset's bypass, or merge the onboarding PR by hand"
fi

echo
if ((fails > 0)); then
  echo "$fails check(s) failed: fix the FAIL lines above, then re-run"
  exit 1
fi
if ((unknowns > 0)); then
  echo "no check failed, but $unknowns could not run: see the UNKNOWN lines above"
  exit 2
fi
echo "all checks passed"
