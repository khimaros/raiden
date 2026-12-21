# <img src="docs/media/icon.svg" alt="" width="40"> raiden

provision and maintain full-disk-encrypted RAID systems on Debian GNU/Linux from a single static binary.

![raiden CLI dry-run RAID plan](docs/media/hero.png)

status: active | tags: linux, cli

building an encrypted multi-disk Linux host by hand across GPT, EFI, `/boot`, LUKS, RAID, and initramfs hooks is slow and fragile when a drive fails. raiden drives provisioning from one TOML config with step-level checkpoints, records the resolved layout in an on-disk manifest, and stays installed for diagnostics, scrubbing, rescue, and physical disk replacement.

## features

- **six encrypted RAID stacks**: supports `dm-crypt~md~lvm~ext4` (recommended, AEAD), `dm-crypt~md~lvm~xfs`, `dm-crypt~btrfs`, `dm-crypt~zfs`, `dm-integrity~md~dm-crypt~lvm~ext4`, and experimental `dm-crypt~bcachefs`.
- **survivor-ready boot mirrors**: every member disk gets an independent bootable ESP and ext4 `/boot` sharing one filesystem UUID (synced automatically by kernel and GRUB hooks), so losing any disk -- including the first -- still boots.
- **dry-run, checkpointing, and resume**: preview exact shell commands with `--dry-run`, validate configs with `config validate`, and resume interrupted runs with `--resume` without replaying completed steps.
- **post-install lifecycle tools**: run `doctor --fix` to repair drifted mirrors or hooks, `replace --with` for physical disk swaps, `status --bad-files` to map md read errors to files, `rescue` from a LiveCD, and `recover` from the initramfs rescue shell.
- **verified in libvirt/KVM**: an automated VM harness installs each stack on synthetic disks, injects member and boot failures, and grades recovery reports (see [ANALYSIS.md](ANALYSIS.md) and [tests/vm/README.md](tests/vm/README.md)).

## quick start

install the prebuilt static Linux binary with [reap](https://github.com/khimaros/reap):

```sh
reap install github.com/khimaros/raiden
raiden --version
```

on a Debian LiveCD (or without `reap`), fetch and verify the release binary with [install.sh](install.sh) (or run [livecd.sh](livecd.sh) to launch inside `screen`), or download an archive and `SHA256SUMS` from [GitHub Releases](https://github.com/khimaros/raiden/releases):

```sh
wget -qO- https://raw.githubusercontent.com/khimaros/raiden/master/install.sh | sh
raiden init                      # discover disks and generate raiden.toml
raiden install --dry-run         # inspect every command without touching disks
raiden install                   # confirm erase, enter password, and provision
```

## usage

```sh
raiden config show                    # resolved config + derived partition layout
raiden devices                        # member disks, by-id links, and crypt names
raiden install --from mount           # resume an install from a named phase
raiden doctor                         # audit disks, mounts, arrays, initrd, and hooks
raiden doctor --fix --dry-run         # preview auto-repairs before applying
raiden status --bad-files             # map md read errors to affected files
raiden replace --disks vdb --with sde # swap a failed member disk and resilver
raiden sync boot                      # resync independent /boot mirrors from primary
raiden rescue --no-mount              # unlock + assemble from a LiveCD without mounting
raiden recover                        # bring a degraded root online in initramfs
```

global flags include `--config <path>`, `--dry-run`, `--yes`, `--resume`, `--password-file <path>` (or `RAIDEN_PASSWORD`), `-v/--verbose`, and overrides (`--stack`, `--level`, `--members`, `--release`). see [docs/reference.md](docs/reference.md) for full command behavior, [raiden.toml](raiden.toml) for all config keys, and [examples/](examples/) for per-stack configs.

## architecture

```text
member disks (by-id)
  |- p1: ESP (vfat, shared UUID, synced via grub.d hook)
  |- p2: /boot (ext4, shared UUID, synced via kernel hooks; or boot.raid = true)
  `- p3: LUKS2 / dm-crypt (+ optional dm-integrity)
           -> md + LVM (ext4/xfs) | btrfs | zfs | bcachefs
           -> /boot/raiden/manifest.toml (canonical) + /etc/raiden/manifest.toml
```

raiden orchestrates standard Debian system tools (`sgdisk`, `cryptsetup`, `mdadm`, `lvm2`, `zpool`, `btrfs`, `debootstrap`, `grub-install`) through a typed stack trait and persisted install manifest rather than wrapping them in custom daemons. post-install commands read `/boot/raiden/manifest.toml` directly so rescue and maintenance need no hand-kept config.

caveats:
- **destructive installs**: provisioning erases all data on the configured member disks; raiden prompts for confirmation unless `--yes` is passed.
- **degraded btrfs / bcachefs boot**: multi-device `btrfs` and `bcachefs` roots refuse an unattended degraded mount when a member is missing; run `raiden recover` at the initramfs prompt (baked into the initrd by default) and `exit` to continue booting. `md` and `zfs` stacks assemble degraded automatically.
- **experimental bcachefs**: `dm-crypt~bcachefs` relies on out-of-tree DKMS packages from `apt.bcachefs.org`, which currently lag Debian forky's `libsodium26`.

## development

toolchains are pinned in [mise.toml](mise.toml):

```sh
mise install
make                      # build target/release/raiden
make lint                 # cargo fmt check + clippy -D warnings
make test                 # unit, release workflow, and media tests
make test-e2e             # fast hermetic dry-run e2e suite (no VM)
make precommit            # full pre-commit gate
make release              # package static musl tarball + SHA256SUMS into dist/
make media                # regenerate docs/media/hero.png via vhs
make clean-intermediates  # prune heavy intermediates, keep release binaries
```

see [REQUIREMENTS.md](REQUIREMENTS.md), [DESIGN.md](DESIGN.md), [ROADMAP.md](ROADMAP.md), [CONTRIBUTING.md](CONTRIBUTING.md), [ANALYSIS.md](ANALYSIS.md), and [docs/reference.md](docs/reference.md).
