#!/usr/bin/env bash
# api_error_reason ERROR SECONDS: say in fixed words why a kubectl API call failed (#4133).
# ERROR is kubectl's stderr, SECONDS the request timeout. ERROR itself is never printed: it can hold
# the API address, and these logs are public.
api_error_reason() {
  case "$1" in
    *"connection refused"* | *" was refused"*) echo "the API refused the connection (nothing is listening on its port)" ;;
    *Unauthorized* | *"must be logged in"*) echo "the API rejected the login (expired or wrong credentials)" ;;
    *Forbidden*) echo "the API answered, but this login is not allowed to read /readyz" ;;
    *x509* | *"tls: "*) echo "the API's certificate could not be verified" ;;
    *"no such host"*) echo "the API's host name was not found" ;;
    *"host is down"* | *"no route to host"* | *"network is unreachable"*) echo "there is no network route to the API (host down?)" ;;
    *"deadline exceeded"* | *"i/o timeout"* | *"Client.Timeout"*) echo "the API did not answer within ${2}s" ;;
    *"context "*"does not exist"*) echo "the context is not in the kubeconfig" ;;
    *"Error from server"*) echo "the API answered with an error: it is up but not ready" ;;
    *) echo "the API check failed with an error this script does not recognize; run it by hand: kubectl get --raw /readyz" ;;
  esac
}
