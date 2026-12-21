# raiden reference

detailed command behavior, configuration options, and VM harness workflows. see
[README.md](../README.md) for the quick start and [DESIGN.md](../DESIGN.md) for
the full architecture.

## stacks

| identifier | encryption | array | filesystem |
| --- | --- | --- | --- |
| `dm-crypt~md~lvm~ext4` (recommended) | dm-crypt | md | ext4 (lvm) |
| `dm-crypt~md~lvm~xfs` | dm-crypt | md | xfs (lvm) |
| `dm-crypt~btrfs` | dm-crypt | btrfs | btrfs |
| `dm-crypt~zfs` | dm-crypt | zfs | zfs |
| `dm-integrity~md~dm-crypt~lvm~ext4` | dm-integrity + crypt | md | ext4 (lvm) |
| `dm-crypt~bcachefs` (experimental) | dm-crypt | bcachefs | bcachefs |

## livecd workflow

boot a Debian live image (for example `debian-live-*-amd64-standard.iso`); it
autologins as a sudo-capable user. download and run [livecd.sh](../livecd.sh):

```sh
wget https://raw.githubusercontent.com/khimaros/raiden/master/livecd.sh
sh livecd.sh
```

`livecd.sh` elevates with `sudo`, installs `screen`, downloads a prebuilt static
`raiden` binary via [install.sh](../install.sh), and starts a `screen` session
running `raiden init` then `raiden install`. if ssh or the console drops,
reconnect and run `screen -r raiden`. set `RAIDEN_REVIEW=1` to stop after `init`
and inspect `raiden.toml` before running `raiden install`.

## commands

### replace

`raiden replace` rebuilds whole disks by default. passing `--esp`, `--boot`, or
`--root` rebuilds only those layers (`--esp --boot` recovers a corrupted boot
region without triggering a root resilver).

`raiden replace --disks=a --with=c` swaps disk `a` for a new physical disk `c`
(paired by position): the old disk is detached best-effort and left unwiped,
the new disk is wiped, provisioned, and re-added, and the manifest member list
is updated (`a` -> `c`). the replacement adopts the shared ESP and `/boot`
UUIDs so `fstab` stays valid, and `crypttab` is regenerated. `--disks` accepts
a member label, current kernel name, or `/dev/disk/by-id` path; ambiguous names
are rejected (`raiden devices` prints the mapping).

### rescue, mount, run, close, and recover

`rescue`, `mount`, and `close` resolve from `--config` when no install manifest
is present (for example from a LiveCD). `rescue --no-mount` unlocks dm-crypt
and assembles the array while leaving root unmounted for offline `fsck`,
`resize2fs`, or `dd`. `raiden mount` brings the stack up from the first
available survivor; `raiden mount --boot --at /` remounts `/boot` and
`/boot/efi` on a live host.

`raiden run <phases...>` executes an arbitrary ordered list of pipeline phases
(see `raiden run --list-phases`; `rescue --no-mount` equals `raiden run apt
prepare close map`). destructive phases (`reset`, `partition`, `format`) prompt
unless `--yes` is passed.

`raiden recover` brings a degraded root online from the initramfs rescue shell
so boot can continue (`btrfs` and `bcachefs` refuse a multi-device mount when a
member is missing; `md` and `zfs` assemble degraded automatically). when
`install.initramfs_recovery = true` (default), `raiden` and the manifest are
baked into the initrd; run `raiden recover` at the rescue shell, then `exit`.

### sync

`raiden sync boot` and `raiden sync efi` mirror the independent `/boot` and ESP
partitions from the mounted primary. both verify the source first (boot:
read-only `fsck`, `grub.cfg`/kernel/initrd presence, `cryptsetup` in initrd;
efi: `shimx64`/`grubx64` present) and refuse to propagate a broken primary.
`--force` skips verification. kernel `postinst.d`/`postrm.d` hooks run `sync
boot` after `zz-update-grub`, and the `grub.d` hook runs `sync efi` during
`update-grub`. `sync boot` is a no-op when `boot.raid = true`.

### doctor and doctor --fix

`raiden doctor` audits every layer recorded in the manifest: stable by-id
member links, disk presence, `/boot` and `/boot/efi` mounts, `fstab`,
`crypttab` (matched by LUKS UUID), LUKS headers, array health, boot and ESP
mirror drift, GRUB install, initrd contents (`decrypt_keyctl`, `keyctl`,
`cryptsetup`, stack tools, and baked `raiden` + manifest when enabled), hook
executability and content currency, and manifest integrity.

`raiden doctor --fix` repairs auto-fixable issues interactively (or with `--yes`;
preview with `--fix --dry-run`): installs or refreshes missing/stale mirror and
initramfs hooks, re-syncs drifted mirrors, re-stamps divergent `/boot` (`tune2fs`)
or ESP (`mkfs.msdos -i` + resync) UUIDs, records missing `[disks.ids]`, and
applies `crypt_names` mapper renames (swapping crossed names through a temporary
name and aborting if a target name is held outside the array). destructive
layers (`fstab`, `crypttab` structure, LUKS, array state, `grub-install`) are
never auto-modified.

### benchmark

`raiden benchmark` runs a durable-write (`sysbench fileio`, `--file-fsync-all`)
workload on the root filesystem and prints text or `--format json` results.
override `[benchmark]` keys (`size`, `passes`, `rndwr_events`, `seqwr_events`)
via config or matching flags.

## configuration

install-time input is a TOML file (default `./raiden.toml`; see
[raiden.toml](../raiden.toml) and [examples/](../examples/)). precedence from
lowest to highest: built-in defaults, config file, environment, CLI flags.

- **crypt integrity**: ext4/xfs stacks pair with AEAD (`aegis128-plain64`),
  while zfs, btrfs, and dm-integrity stacks use plain `aes-xts` because
  integrity lives in another layer. `crypt.integrity_no_wipe = true` skips the
  slow initial AEAD tag wipe but conflicts with initial md resync (reads of
  unwritten sectors fail until written).
- **LVM and ext4 sizing**: `[lvm] root_size` defaults to `"100%FREE"` (or a
  percentage like `"90%FREE"` or absolute size like `"100G"`). `[ext4] reserved`
  defaults to `"512M"` (`"0"` disables) via `tune2fs -r`, avoiding `mke2fs`'s
  default 5% root reserve on large arrays.
- **boot mode**: by default `[boot] raid = false` gives each disk an
  independent ext4 `/boot` sharing one filesystem UUID, synced by kernel hooks
  so losing any disk (including the first) still boots. set `[boot] raid = true`
  for legacy md RAID1 `/boot`.
- **crypt mapper names**: `[disks] crypt_names` defaults to `"kernel"`
  (`vda3_crypt`, frozen at install). set `"index"` (`raiden0_crypt`, ...) so
  swapped disks adopt their slot name; migrate an existing host by editing the
  manifest and running `raiden doctor --fix`.
- **manifest**: post-install truth is stored at `/boot/raiden/manifest.toml`
  (canonical, readable from a LiveCD without unlocking root) and mirrored to
  `/etc/raiden/manifest.toml`. install also copies the `raiden` binary to
  `/usr/local/sbin/raiden`.
- **unattended installs and resume**: pass `--yes --password-file <path>` (or
  `RAIDEN_PASSWORD`). every step checkpoints; `--resume` continues from the
  next unapplied step. a fresh `raiden install` tears down stale stacks on the
  configured member disks before repartitioning. set `[install] serial_console
  = true` for ttyS0 output across GRUB, kernel, initramfs, and login.

## vm testing

```sh
make test-e2e                                              # fast dry-run e2e (no VM)
make test-vm-unit                                          # VM harness unit tests (no VM)
make test-vm ISO=/path/to/debian-live.iso                  # full libvirt/KVM install + resilience
make test-vm ISO=... STACK=dm-crypt~zfs                    # test a specific stack
make test-vm ISO=... CONFIG=examples/dm-crypt~btrfs.raid1c3.toml
make test-vm ISO=... BENCH=1                               # include sysbench benchmark
```

graded reports and serial console logs land in `tests/vm/reports/`; see
[tests/vm/README.md](../tests/vm/README.md) and [ANALYSIS.md](../ANALYSIS.md).
