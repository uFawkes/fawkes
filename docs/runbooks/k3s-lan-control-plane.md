# The k3s-lan control plane VM

**Audience:** whoever looks after the `k3s-lan` cluster.
**Status:** written for [#4132](https://github.com/uFawkes/fawkes/issues/4132). The steps under
[Move the VM to a boot service](#move-the-vm-to-a-boot-service) have not been run yet. Remove this line once they have.

The control plane of `k3s-lan` is the Lima VM `k3s-server` on the Mac mini `mmm4`. It holds the k3s datastore, the
Secret `openbao/openbao-unseal-key` and OpenBao's volume. **Nothing else holds the stored secrets, so never delete the
VM or its disk.**

Run the commands on `mmm4`, in zsh, as the user who owns the VM. Commands with `sudo` ask for that user's password, so
over SSH use `ssh -t mmm4`. First, once per terminal:

```bash
export PATH=/opt/homebrew/bin:$PATH
SERVICE=system/io.lima-vm.daemon.k3s-server
PLIST=/Library/LaunchDaemons/io.lima-vm.daemon.k3s-server.plist
DISK=~/.lima/k3s-server/disk
```

## Check

```bash
limactl list k3s-server                                                   # Running
launchctl print $SERVICE | grep -E 'state =|exit timeout|spawn type'      # running, 60
```

From a machine with the `k3s-lan` context:

```bash
kubectl --context k3s-lan get nodes                                       # all Ready
kubectl --context k3s-lan -n openbao get pod openbao-0                    # 1/1, so unsealed
```

## Stop

```bash
limactl stop k3s-server
limactl list k3s-server    # Stopped
lsof "$DISK"               # prints nothing
```

The stop command can hang after the VM has stopped. If the last two checks are good, press Ctrl-C. The service stays
loaded and does not start the VM again until the next restart of the Mac, or until you start it.

**Always stop the VM before you restart or shut down `mmm4`.** macOS ends the VM the moment a shutdown begins, before the
guest is told to stop ([lima#6077](https://github.com/lima-vm/lima/issues/6077), open). To the VM that is a power cut.

## Start

```bash
sudo launchctl kickstart $SERVICE
```

**Don't use `limactl start`.** It starts the VM inside your own login or SSH session instead of the service, which is the
fault this setup removes.

## After a restart or a power cut

FileVault is on, so nothing on `mmm4` starts until someone unlocks the disk. There are two ways:

- At the screen: log in.
- Over the network: `ssh mmm4` with the account **password** (keys don't work yet). The connection closes while macOS
  unlocks the disk. Connect again after a minute. See `man apple_ssh_and_filevault`.

The VM then starts by itself. Allow five minutes, then run [Check](#check).

For a planned restart, stop the VM, then run `sudo fdesetup authrestart`. It unlocks the disk for that one restart.

## When it does not come back

| Symptom | Look at | Do |
| --- | --- | --- |
| The service is not loaded | `ls $PLIST` | `sudo launchctl bootstrap system $PLIST` |
| The service keeps restarting | `tail -20 ~/.lima/k3s-server/launchd.stderr.log` | Fix the error shown. A `sudo` error means the rules are out of date: `limactl sudoers --check` |
| The VM runs, but has no LAN address | `tail -20 ~/.lima/_networks/bridged_socket_vmnet.stderr.log` | [Stop](#stop), then [start](#start) |
| The VM's disk is read-only | `df -h /System/Volumes/Data` on `mmm4` | Free space on the Mac **before** you restart the VM |
| The node is Ready, but pods don't start, or `exec` says "container does not exist" | `kubectl --context k3s-lan get pods -A` | [Stop](#stop), then [start](#start) |
| OpenBao is sealed | `kubectl --context k3s-lan -n openbao logs openbao-0` | Check that Secret `openbao/openbao-unseal-key` exists. Never recreate it |

## Move the VM to a boot service

Do this once. The cluster is down twice, for about five minutes each time. Use Terminal on `mmm4` itself or through
Screen Sharing: step 3 needs a login session.

**1. Stop the VM and keep a copy.** Follow [Stop](#stop). Then clone the disk, which takes no space at first and grows as
the VM writes:

```bash
mkdir -p ~/k3s-server-before-boot-service
cp -c "$DISK" ~/.lima/k3s-server/{lima.yaml,vz-efi,vz-identifier} ~/k3s-server-before-boot-service/
ls -l ~/k3s-server-before-boot-service    # four files, disk is 64424509440 bytes
```

The copy is on the same drive. It covers a mistake in these steps, not a dead drive.

**2. Update Lima.** 2.3.0 gives the VM 5 seconds to shut down, and 2.3.1 and later give it 60
([lima#5765](https://github.com/lima-vm/lima/issues/5765)).

```bash
brew upgrade lima
limactl --version            # 2.3.2 or later
limactl sudoers --check      # up-to-date
```

If the last command says the file is out of date:
`limactl sudoers | sudo tee /etc/sudoers.d/lima`, then check again.

**3. Turn off the start at login**, so two starters can't compete:

```bash
limactl autostart disable k3s-server
ls ~/Library/LaunchAgents | grep lima    # prints nothing
```

**4. Turn on the start at boot.** This also starts the VM:

```bash
limactl autostart enable --condition=boot k3s-server
```

Wait until [Check](#check) passes.

**5. Remove the throttle.** Lima 2.3.2 marks the service as background work, and macOS then slows its network and disk use
([lima#6041](https://github.com/lima-vm/lima/issues/6041)). The fix is merged, but not in a release yet. Skip this step if
`plutil -p $PLIST | grep ProcessType` prints nothing.

[Stop](#stop) the VM, then:

```bash
sudo launchctl bootout $SERVICE
sudo plutil -replace ProcessType -string Standard $PLIST
sudo launchctl bootstrap system $PLIST
```

**6. Test it.** Run [Check](#check) after each:

1. Log out of the console on `mmm4`, and wait two minutes. All nodes stay Ready.
2. Log in again. `pgrep -fl 'limactl hostagent'` shows one process, with the same process ID as before.
3. Stop the VM, then `sudo fdesetup authrestart`. Don't log in. Over SSH, `who` shows no `console` line, and the cluster
   comes back.

**7. Delete the copy** once the cluster has been healthy for a few days: `rm -r ~/k3s-server-before-boot-service`.

### Undo

[Stop](#stop) the VM. Then `limactl autostart disable k3s-server`, `limactl autostart enable k3s-server` and
`limactl start k3s-server` bring back the start at login.
