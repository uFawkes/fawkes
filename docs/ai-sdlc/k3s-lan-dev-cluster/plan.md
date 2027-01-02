# Plan: k3s-lan as a usable dev-test cluster

Issue: [#2903](https://github.com/paruff/fawkes/issues/2903) (consolidates #2770, #2351, #1922). Status, topology and the
full action list live in the issue. This plan records what each PR changes and how it is verified.

## Join a Mac as a colima worker

`scripts/homelab/join-colima-worker.sh` makes a Mac a `k3s-lan` worker: a colima profile with containerd and bridged
networking, plus a k3s agent pinned to the server's version on `col0`. Colima's built-in `kubernetes` stays off, because
it would start a separate cluster. The join token travels over stdin into a root-only file, never through argv. The
`fawkes.io/intermittent` taint is opt-in (`INTERMITTENT=true`) for machines that power down. A login item restarts the
profile after a reboot.

## The control plane VM starts at boot

Issue: [#4132](https://github.com/uFawkes/fawkes/issues/4132). Lima's own boot mode (`limactl autostart enable
--condition=boot`, Lima 2.2 and later) replaces the start at login, so a logout on `mmm4` cannot stop the VM. The issue
proposed hand-written LaunchDaemons for the VM and for `socket_vmnet`. They aren't needed: Lima installs the first and
starts the second itself. Lima goes to 2.3.2 first, for the 60-second stop timeout. Steps, limits and recovery:
[the runbook](../../runbooks/k3s-lan-control-plane.md).

## Verification Strategy

- `tests/bats/unit/test_join_colima_worker.bats`: written first and red (script missing), green now. Covers the
  required variables, profile flags, agent flags, the opt-in taint, the token never in argv or output, an already
  running agent not reinstalled, and the login item. A mutation (the token passed in argv) turns the token test red.
- Real run on the mbp18 `lan` profile: agent already running, so the install was skipped; the login item was
  rewritten (`plutil -lint` OK); `colima-lan` stayed `Ready`.
- First fresh join: the mbp13. `kubectl --context k3s-lan get nodes` shows it `Ready` at the server's version.
- ingress-nginx's default backend (`defaultbackend-amd64`) pins `kubernetes.io/arch: amd64`:
  `tests/unit/test_ingress_default_backend_amd64.py`, written first and red. On k3s-lan, after sync, the
  default-backend pod runs on an amd64 node and `ingress-nginx` reads Healthy.
- ingress-nginx's controller runs AppArmor `Unconfined` and restates the chart's hardening:
  `tests/unit/test_ingress_controller_apparmor.py`, written first and red; `helm template` (chart 4.15.1)
  renders the same context as the hand-patched pods that work. On k3s-lan, after sync, both controller
  pods are Ready, nginx reloads without `Permission denied`, and `ingress-nginx` reads Healthy.
- The control plane VM survives a logout: step 6 of [the runbook](../../runbooks/k3s-lan-control-plane.md), run by the
  owner on `mmm4`. After a logout, a new login and a restart with nobody logged in, all three nodes read `Ready` and
  `openbao-0` is 1/1. Results go on #4132.
