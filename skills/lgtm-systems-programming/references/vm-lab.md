# The direct-qemu VM lab: standing it up and using it

A disposable Fedora KVM guest is where kernel-side code runs — **never your own
machine**. You build on the host (fast toolchain, your editor), ship the binary
into the guest, and load it there under `sudo`. The guest is cattle: snapshot
it, wreck it with a destructive demo, revert in seconds.

## Architecture

- **Host** = your laptop/workstation: builds binaries, runs any observability
  stack as a container, runs the guest's `qemu-system-x86_64` process directly
  as your own user. eBPF/kernel code is **never loaded here.**
- **Guest(s)** = `${LAB_PREFIX}-target` (and optionally `${LAB_PREFIX}-peer`).
  Fedora Cloud Base via cloud-init, booted straight with
  `qemu-system-x86_64` — no libvirt daemon, no svirt/SELinux guest labeling,
  no confined guest agent. Networking is SLIRP (below); ssh reaches each
  guest through a host-loopback port forward.
- **One knob:** `LAB_PREFIX` names everything. Default `lab` → `lab-target` /
  `lab-peer`. Set it to your project: `export LAB_PREFIX=myproject`.

## Why not libvirt

The lab used to be libvirt-based: passt networking plus ssh over AF_VSOCK via
`libvirt-ssh-proxy`. On a real host that path failed in every way tried:

- **ssh over vsock never came up in the guest.** The guest-side unit that is
  supposed to start sshd on vsock (`systemd-ssh-generator`, systemd ≥ 256)
  didn't fire, so there was nothing on the vsock side to connect to.
- **The passt backend gave the guest no IPv4.** With no outbound network,
  cloud-init's `dnf makecache`/package install step hung indefinitely on
  first boot.
- **libvirt rejects a `<portForward>` on the SLIRP backend.** There is no
  supported way to get a host-reachable port forward once you fall back to
  QEMU's plain user-mode networking under libvirt.
- **A raw `<qemu:arg>` device hit a q35 PCI slot conflict.** Hand-adding a
  hostfwd-capable NIC via libvirt's passthrough XML collided with the slots
  the q35 machine type had already assigned.
- **`qemu-guest-agent` is SELinux-confined** (`virt_qemu_ga_t`), so even
  inspecting the wedged guest from the host agent channel didn't work.
- **A hung host ssh-agent stalled auth anyway.** Independent of all of the
  above, a host ssh-agent holding a passphrase-protected personal key can
  hang on signing, so even a reachable sshd never got past authentication.

Running `qemu-system-x86_64` directly as the user sidesteps every one of
these: no libvirt daemon, no svirt labeling, no guest agent, and (with a
dedicated lab key) no dependency on the host's ssh-agent at all.

## Networking: SLIRP + hostfwd, nothing changed on the host

The lab must never put the host at risk, and the host is often shared by
several engineers whose other software (Docker, Podman, firewalld zones) you
don't control. So the guest uses no host networking state at all:

- **SLIRP user networking** (`-nic user,...`): QEMU's built-in user-mode
  network stack. The guest gets a fixed address (`10.0.2.15`) with outbound
  NAT and DNS supplied entirely inside the qemu process — no bridge, no NAT
  chain, no host firewall rule. A container engine's `FORWARD DROP` policy on
  the host cannot interfere, because no guest packet ever reaches the host's
  forwarding path.
- **hostfwd for ssh** (`hostfwd=tcp:127.0.0.1:<port>-:22`): maps a host
  loopback port straight to the guest's sshd. `<prefix>-target` listens on
  `127.0.0.1:2222`, `<prefix>-peer` on `127.0.0.1:2223` (override with
  `SSH_FWD_PORT` / `PEER_FWD_PORT`). `lab-ssh.sh` writes a lab-only ssh config
  pointing each `<prefix>-*` alias at its port, with a lab-only known_hosts
  file. Use that config for copies too:
  `scp -F "$(scripts/lab/lab-ssh.sh --config)" f <vm>:`.
- **Serial console logged to a plain file** (`-serial file:<cache>/<vm>-console.log`),
  owned by you: `tail -f` it during boot and cloud-init for real visibility,
  with no svirt labeling or guest-agent indirection in the way.
- **Dedicated, passphrase-less lab key.** `provision-vm.sh` generates
  `$CACHE_DIR/lab_key` once and authorizes its `.pub` in the guest via
  cloud-init. `lab-ssh.sh` connects with `IdentitiesOnly yes` and
  `IdentityAgent none`, so a hanging or passphrase-locked host ssh-agent never
  blocks a lab ssh. This key is lab-only, lives outside the repo tree under
  `$CACHE_DIR`, and must never be committed.
- **Lifecycle via pidfile + QMP.** Each guest is started with `-pidfile` and
  `-qmp unix:<cache>/<vm>-qmp.sock,server=on,wait=off`. `lab-down.sh` sends
  `system_powerdown` over QMP and waits on the pidfile; `snapshot-vm.sh` /
  `revert-vm.sh` send `human-monitor-command` `savevm`/`loadvm`; `destroy-vm.sh`
  kills the pid and removes the guest's files. `qmp-send.sh` is the shared QMP
  handshake helper the others call.

The cost: the two guests cannot reach each other over this network (each is
an isolated SLIRP instance). A two-guest networking test needs a deliberate
design (candidate: a second NIC as a QEMU UDP-socket point-to-point link on
host loopback, `-nic socket,udp=...`; **unverified**, prove it before relying
on it), never a change to the host's firewall.

## Host prerequisites (once)

```bash
sudo dnf install -y qemu-system-x86 qemu-img cloud-utils
# /dev/kvm is typically already world-accessible (0666); if not:
#   ls -l /dev/kvm   and add yourself to the kvm group if it's group-restricted.
```

No libvirt package, no daemon to enable, no group membership required beyond
`/dev/kvm` access. `provision-vm.sh` generates its own dedicated lab ssh key
on first run — you don't need `~/.ssh/id_ed25519` for this.

## Standing up a guest

```bash
export LAB_PREFIX=myproject
scripts/lab/provision-vm.sh "$LAB_PREFIX-target"     # downloads Fedora Cloud once, layers an overlay disk
# watch it boot:
tail -f "$HOME/${LAB_PREFIX}-lab/${LAB_PREFIX}-target-console.log"
# wait for ssh, then confirm readiness:
scripts/lab/lab-ssh.sh "$LAB_PREFIX-target" --wait
scripts/lab/lab-ssh.sh "$LAB_PREFIX-target" cat /var/log/lab-ready   # expect "BTF: present" + kernel
scripts/lab/snapshot-vm.sh "$LAB_PREFIX-target"      # snapshot 'lab-ready' now it's tooled — your revert point
```

Notes:
- **Check package names, not just that the install ran.** On Fedora 44,
  `rt-tests` is an unrelated package; `cyclictest` ships in `realtime-tests`.
  The readiness marker must probe each tool (`command -v cyclictest`), so a
  wrong name surfaces as `INCOMPLETE` instead of a silent gap.
- **A readiness marker probes the running service, not the binary.** `command -v
  docker` passes while `dockerd` is crash-looping; check `docker info`.
- **Booting a custom kernel on Fedora Cloud: set the default by BLS entry id.**
  `/boot` is a btrfs subvolume there, grubby mis-resolves paths
  (`/boot/boot/vmlinuz-…`) and `--set-default` silently does nothing. Use
  `grub2-set-default <id from /boot/loader/entries>`, then check `uname -rv`
  after the reboot.
- **Fedora's realtime kernel config drops legacy iptables**
  (`CONFIG_NETFILTER_XTABLES_LEGACY` unset). Install `iptables-nft` and select it
  with `alternatives --set iptables /usr/bin/iptables-nft`, or Docker fails to
  start on the RT kernel. Mainline PREEMPT_RT also has no `/sys/kernel/realtime`:
  verify with `uname -v` and `CONFIG_PREEMPT_RT=y` in `/boot/config-$(uname -r)`.
- **Pin and verify the base image filename.** `provision-vm.sh` pins a Fedora
  Cloud Base qcow2 name that can 404 when the mirror rolls; confirm/override
  `BASE_IMG` at the URL in the script header before the first download.
- **Confirm BTF.** CO-RE needs `/sys/kernel/btf/vmlinux`; the cloud-init
  `runcmd` writes `BTF: present` to `/var/log/lab-ready`. No BTF → fentry/fexit
  and CO-RE won't load.
- **Customize the toolset** in `cloud-init/user-data.tmpl` — the shipped package
  set is kernel-tooling-heavy (clang/llvm, bpftool, bpftrace, bcc, libbpf-devel,
  perf, dwarves) plus `openssh-server`, which the hostfwd depends on. Trim or
  extend the rest for your subject; leave `openssh-server` and the `sshd`
  enable step alone.

## Daily lifecycle

```bash
scripts/lab/lab-up.sh                        # start guests, wait for ssh
scripts/lab/lab-ssh.sh [vm [command...]]     # ssh via the generated config
scripts/lab/snapshot-vm.sh "$LAB_PREFIX-target"        # (re)take 'lab-ready' after tooling changes
scripts/lab/revert-vm.sh   "$LAB_PREFIX-target"        # undo a destructive demo in seconds
scripts/lab/lab-down.sh                      # graceful ACPI shutdown; FORCE=1 to power off a stuck guest
scripts/lab/destroy-vm.sh  "$LAB_PREFIX-target"        # tear all the way down, disks included
```

## Conventions for using the lab

- **Build on the host, run in the guest.** `cargo build --release` (or `clang
  -target bpf`) on the host; `scp`/`rsync` the artifact with `-F "$(scripts/lab/lab-ssh.sh --config)"` to `<vm>:`; load it under `sudo` on
  the guest. eBPF **never** loads on the host — safety and reproducibility.
- **Snapshot before destructive work, revert after.** Take `lab-ready` once the
  guest is fully tooled. Offensive/enforcement demos (memory writes, syscall
  denials, policy edits) get a `revert-vm.sh` afterward — cheaper and cleaner
  than un-doing by hand.
- **Bring the lab down when done.** A running guest burns CPU (and an orphaned
  in-guest load generator can peg a core). `lab-down.sh` at the end of a session;
  the guest's disks and snapshots survive for next time.
- **Reap backgrounded processes on demo exit.** Demos that launch guest-side load
  generators must `trap` cleanup on EXIT/INT/TERM and `pkill` them on the guest —
  otherwise they outlive the demo and skew the next run (and CPU).
- **One physical VM ⇒ verification is serial.** Don't fan out parallel agents
  that all SSH into the same guest and fight over it. Scout/verify behavior
  inline (serial), then parallelize only independent work (e.g. doc updates).
- **Recover from the host when the guest wedges.** If a demo breaks the guest's
  own userland (you can't `sudo` inside it), power-cycle it from the host
  (`destroy-vm.sh` + `provision-vm.sh`, or `lab-down.sh` + `lab-up.sh`), or
  `revert-vm.sh` to the last good snapshot.
- **zsh doesn't word-split unquoted variables.** `$SSH`/`$SSHOPTS` holding
  multiple flags won't split the way bash does — use literal ssh flags, an
  array, or pipe a script via `ssh host 'bash -s' <<'EOF'`.

## Reparameterizing for a new project

Everything keys off `LAB_PREFIX`. The scripts also read a small cache dir
(`$HOME/${LAB_PREFIX}-lab`, override with `LAB_CACHE`) that holds the base
image, each guest's overlay disk, its dedicated lab ssh key, its console log,
and its QMP socket/pidfile — and the cloud-init template writes
`/var/log/lab-ready` inside the guest. To adopt in a new repo: copy
`scripts/lab/` in, set `export LAB_PREFIX=<project>`, edit the package list in
`cloud-init/user-data.tmpl` for your subject (keep `openssh-server`), and
you're provisioning.
