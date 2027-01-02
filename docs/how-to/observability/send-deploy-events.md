---
title: Send Deploy Events from Your Own CI/CD
description: Get DORA metrics in Fawkes for a service that another CI/CD tool builds and deploys
---

# Send deploy events from your own CI/CD

Keep your CI/CD tool and still see your service on the Fawkes DORA dashboard. Your pipeline sends one event after each
production deploy. From those events Fawkes works out deployment frequency, change lead time and change failure rate.

The event is a CDEvents `service.deployed`, sent as OpenTelemetry metrics over HTTP. Any tool that can run `curl` can
send it.

## Before you start

Ask your Fawkes platform team for:

- the events URL, for example `https://otlp.platform.ufawkes.dev`
- the events token. Store it as a secret in your CI/CD tool, never in the repo.

## Add the step

Run this as the last step of your production deploy, whether the deploy worked or not. Set these variables first:

| Variable | Value |
| --- | --- |
| `FAWKES_EVENTS_URL` | The events URL, without a path |
| `FAWKES_EVENTS_TOKEN` | The events token, from your CI/CD tool's secrets |
| `SERVICE` | Your service's name, the same every time |
| `OUTCOME` | `success` or `failure` |
| `FIRST_COMMIT_AT` | When the change's first commit was made, in Unix seconds. `git log -1 --format=%ct <sha>` prints it |

```bash
set -euo pipefail
now=$(date +%s)
target='{"key":"service","value":{"stringValue":"'"$SERVICE"'"}},
  {"key":"deployment.environment.name","value":{"stringValue":"production"}}'
body=$(cat << JSON
{"resourceMetrics": [{"scopeMetrics": [{"metrics": [
  {"name": "cdevents.service.deployed", "sum": {
    "aggregationTemporality": 1, "isMonotonic": true, "dataPoints": [{
      "startTimeUnixNano": "$((now - 1))000000000", "timeUnixNano": "${now}000000000", "asInt": "1",
      "attributes": [$target, {"key": "outcome", "value": {"stringValue": "$OUTCOME"}}]}]}},
  {"name": "cdevents.change.lead_time", "unit": "s", "gauge": {"dataPoints": [{
    "timeUnixNano": "${now}000000000", "asDouble": $((now - FIRST_COMMIT_AT)),
    "attributes": [$target]}]}}
]}]}]}
JSON
)
for attempt in 1 2 3; do
  rc=0
  status=$(curl --silent --show-error --max-time 10 --output /dev/null --write-out '%{http_code}' \
    -H "Authorization: Bearer $FAWKES_EVENTS_TOKEN" \
    -H 'Content-Type: application/json' \
    --data "$body" "$FAWKES_EVENTS_URL/v1/metrics") || rc=$?
  case "$rc:$status" in
    0:2??) exit 0 ;;
    6:* | 7:* | 0:503) ;;
    *) echo "Fawkes did not take the event (curl exit $rc, HTTP $status)" >&2; exit 1 ;;
  esac
  [ "$attempt" = 3 ] && break
  echo "Fawkes did not receive the event (curl exit $rc, HTTP $status); trying again" >&2
  sleep $((attempt * 5))
done
echo "Fawkes did not receive the event after 3 tries" >&2
exit 1
```

The step fails if Fawkes rejects the event. If a missing metric shouldn't fail your deploy, let your CI/CD tool ignore
this step's result.

The step tries again, up to 3 times, only when the event surely didn't reach Fawkes: the address couldn't be found or
reached (curl exit 6 or 7), or Fawkes answered 503. It doesn't try again after a timeout, a 500, a 502 or a 504,
because Fawkes may already have counted the event, and a second copy would count the deploy twice.

## Check that it worked

About five minutes after a deploy, open the DORA dashboard in Grafana and choose your service in the **Service** list.

## What counts

- Send one event per production deploy. Two events mean two deploys.
- Change failure rate is failed deploys over all deploys. Fawkes doesn't see incidents in your own tools.
- If Argo CD in Fawkes also deploys the service, its numbers are used and your deploy events aren't counted.
- Fawkes counts the last 30 days.

## If it fails

| Response | Cause |
| --- | --- |
| 401 | The token is missing or wrong, or Fawkes has rotated it |
| 400 | The body isn't valid. Check that `FIRST_COMMIT_AT` is a whole number |
| 503 | Too many requests from your address in a short time |
