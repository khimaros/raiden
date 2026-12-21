.PHONY: build release dist package checksums bump media lint precommit test test-release test-media test-e2e test-vm-unit test-vm test-vm-install test-vm-boot analysis fmt clippy clean clean-build clean-intermediates clean-deps

# what `make clean-build` takes besides cargo's output: pytest's and python's
# caches and staged release artifacts, which the next run makes again offline.
CLEAN_BUILD := tests/.pytest_cache dist
# `make clean-deps`: the test venvs, which the next `uv run` fetches again.
# NOT tests/vm/reports or any report.md (graded vm runs); no target takes those.
CLEAN_DEPS := tests/.venv tests/vm/.venv
# `make clean-intermediates`: target less the files at the top of each
# release/ dir, including the static binary `make dist` publishes. the next
# build compiles every crate again
CLEAN_INTERMEDIATES := target

build:
	cargo build --release

# fully static linux binary for live environments: no toolchain or shared libs
# needed on the target, so a bare Debian live can `wget` it and run (see
# install.sh). requires the musl target (rustup target add $(DIST_TARGET)).
DIST_TARGET ?= x86_64-unknown-linux-musl
DIST_DIR ?= dist
DIST_BIN := raiden
DIST_FILES := LICENSE README.md
REMAP_FLAGS = --remap-path-prefix=$(CURDIR)=/src --remap-path-prefix=$(HOME)=/build
MUSL_RUSTFLAGS = -C link-self-contained=yes $(REMAP_FLAGS)

dist:
	RUSTFLAGS="$(REMAP_FLAGS)" \
	CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER="rust-lld" \
	CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_RUSTFLAGS="$(MUSL_RUSTFLAGS)" \
	CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER="rust-lld" \
	CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_RUSTFLAGS="$(MUSL_RUSTFLAGS)" \
	cargo build --release --locked --target "$(DIST_TARGET)"
	@echo "built target/$(DIST_TARGET)/release/$(DIST_BIN)"

# stage a reap-compatible tarball into $(DIST_DIR). runnable locally or from CI
# so release packaging stays forge-portable.
package: dist
	@tag="$(RELEASE_TAG)"; \
	if [ -z "$$tag" ]; then \
		tag="v$$(sed -n 's/^version = "\([^"]*\)"/\1/p; T; q' Cargo.toml)"; \
	fi; \
	name="$(DIST_BIN)-$$tag-$(DIST_TARGET)"; \
	mkdir -p "$(DIST_DIR)/$$name"; \
	cp "target/$(DIST_TARGET)/release/$(DIST_BIN)" "$(DIST_DIR)/$$name/$(DIST_BIN)"; \
	for f in $(DIST_FILES); do \
		[ -f "$$f" ] && cp "$$f" "$(DIST_DIR)/$$name/"; \
	done; \
	tar -C "$(DIST_DIR)" -czf "$(DIST_DIR)/$$name.tar.gz" "$$name"; \
	rm -rf "$(DIST_DIR)/$$name"; \
	echo "packaged $(DIST_DIR)/$$name.tar.gz"

# write sorted sha256 checksums for all staged release assets.
checksums:
	cd "$(DIST_DIR)" && LC_ALL=C sha256sum $(DIST_BIN)-* > SHA256SUMS

# forge-portable local release packaging + checksums into $(DIST_DIR).
release: package checksums

# file-only version bump (defaults to minor: X.Y.Z -> X.(Y+1).0; no git mutations).
# overrides: LEVEL=patch|minor|major or VERSION=X.Y.Z.
LEVEL ?= minor
bump:
	python3 scripts/bump.py --level "$(LEVEL)" $(if $(VERSION),--version "$(VERSION)")

# deterministic dark OLED hero screenshot via vhs (uses synthetic fixture disks).
media: build
	vhs docs/media/hero.tape

precommit: fmt lint build test test-e2e

lint:
	cargo fmt --all -- --check
	cargo clippy --all-targets -- -D warnings

test-release:
	python3 -m unittest tests/test_release.py

test-media:
	python3 -m unittest tests/test_media.py

fmt:
	cargo fmt --all

clippy:
	cargo clippy --all-targets -- -D warnings

test: test-release test-media
	cargo test

# fast, hermetic e2e: planning, validation, and resume via --dry-run (no vm).
test-e2e: build
	cd tests && uv run pytest

# unit tests for the vm harness logic (report, config, domain xml); no vm.
test-vm-unit:
	cd tests/vm && uv run pytest

# full libvirt vm install + resilience run. requires kvm and ISO=<debian live>.
# the graded report is written to a timestamped file under tests/vm/reports/ so
# every run is kept; OUT=<path> overrides it. optional: STACK=<stack> (installs
# the matching examples/ config), CONFIG=<path> (a specific config instead),
# SCENARIO=<name[,name]> (subset; see --list-scenarios), BENCH=1 (add the costly
# sysbench pass for a perf report; off by default), TAG=<label>
# (folded into the report filename, eg. to tell same-stack levels apart like
# raid6 vs raid10), BOOT_RAID=1 (md raid1 /boot instead of the default independent
# /boot), KEEP=1 (leave the vm + disks + console.log for inspection).
test-vm: build
	cd tests/vm && uv run python -m raiden_e2e.run --iso "$(ISO)" --stack "$(or $(STACK),dm-crypt~md~lvm~ext4)" $(if $(CONFIG),--config "$(CONFIG)") $(if $(SCENARIO),--scenario "$(SCENARIO)") $(if $(BENCH),--benchmark) $(if $(TAG),--tag "$(TAG)") $(if $(BOOT_RAID),--boot-raid) $(if $(KEEP),--keep) $(if $(OUT),--out "$(OUT)")

# fast live/install check: boot the livecd, run the install (through livecd.sh, as
# on real hardware), and stop before the post-install scenarios. ISO=<debian live>;
# optional STACK=, CONFIG=, BOOT_RAID=1, KEEP=1.
test-vm-install: build
	cd tests/vm && uv run python -m raiden_e2e.run --iso "$(ISO)" --install-only --stack "$(or $(STACK),dm-crypt~md~lvm~ext4)" $(if $(CONFIG),--config "$(CONFIG)") $(if $(BOOT_RAID),--boot-raid) $(if $(KEEP),--keep) --tag install $(if $(OUT),--out "$(OUT)")

# standalone boot-corruption test on a fresh install. kept out of the default run
# (bundled after the other corruptions its boot failures would be confounded by
# accumulated state), so it gets its own clean install here. ISO=<debian live>.
# optional: STACK=, CONFIG=, KEEP=1, BOOT_RAID=1 (as above).
test-vm-boot: build
	cd tests/vm && uv run python -m raiden_e2e.run --iso "$(ISO)" --stack "$(or $(STACK),dm-crypt~md~lvm~ext4)" $(if $(CONFIG),--config "$(CONFIG)") $(if $(BOOT_RAID),--boot-raid) $(if $(KEEP),--keep) --scenario corrupt_efiboot --tag boot $(if $(OUT),--out "$(OUT)")

# supervised vm run: pauses for the operator on unexpected console state.
analysis: build
	cd tests/vm && uv run python -m raiden_e2e.run --interactive --iso "$(ISO)" --stack "$(or $(STACK),dm-crypt~md~lvm~ext4)" $(if $(CONFIG),--config "$(CONFIG)") --tag analysis $(if $(OUT),--out "$(OUT)")

clean-build:
	cargo clean
	rm -rf $(CLEAN_BUILD)
	find tests -name __pycache__ -not -path '*/.venv/*' -prune -exec rm -rf {} +

clean-intermediates:
	for t in $(CLEAN_INTERMEDIATES); do [ ! -d $$t ] || { \
		find $$t -regextype posix-extended ! -type d ! -name CACHEDIR.TAG \
			\( -name '*.d' -o ! -regex "$$t/([^/]+/)?release/[^/]+" \) -delete && \
		find $$t -mindepth 1 -type d -empty -delete; } || exit 1; done
	find tests -name __pycache__ -not -path '*/.venv/*' -prune -exec rm -rf {} +

clean-deps:
	rm -rf $(CLEAN_DEPS)

clean: clean-build clean-deps
