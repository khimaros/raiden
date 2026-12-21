#!/usr/bin/env python3
"""static checks on release workflow, version sync, and bump helper for precommit."""

import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github/workflows/release.yml"
RELEASE_NOTES = REPO / ".github/release-notes.md"
MAKEFILE = REPO / "Makefile"
MISE_TOML = REPO / "mise.toml"
INSTALL_SH = REPO / "install.sh"
CARGO_TOML = REPO / "Cargo.toml"
BUILD_RS = REPO / "build.rs"
CLI_RS = REPO / "src/cli.rs"
BUMP_SCRIPT = REPO / "scripts/bump.py"

SHA_USES = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)")
FULL_SHA = re.compile(r"^[^@]+@[0-9a-f]{40}$")
BAD_TAG_GLOB = re.compile(r"v\[0-9\]\+")
LOCAL_PATH = re.compile(r"(/home/|/Users/)")
LINUX_MUSL_TARGETS = ("x86_64-unknown-linux-musl", "aarch64-unknown-linux-musl")


def load_bump_module():
    spec = importlib.util.spec_from_file_location("raiden_bump", BUMP_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")
        cls.makefile = MAKEFILE.read_text(encoding="utf-8")
        cls.cargo_toml = CARGO_TOML.read_text(encoding="utf-8")

    def test_exists_and_ascii(self):
        self.assertTrue(WORKFLOW.is_file())
        self.assertTrue(self.text.isascii(), "workflow must be ASCII only")

    def test_tag_glob_and_strict_check(self):
        top = self.text.split("\njobs:", 1)[0]
        self.assertIsNone(
            BAD_TAG_GLOB.search(top),
            "github actions tag filters use glob syntax, not regex '+'",
        )
        self.assertIn("v[0-9]*.[0-9]*.[0-9]*", top)
        self.assertIn(r"^v[0-9]+\.[0-9]+\.[0-9]+$", self.text)

    def test_manifest_version_matches_tag(self):
        self.assertIn(
            "GITHUB_REF_NAME#v",
            self.text,
            "check job must verify Cargo.toml version == tag",
        )
        self.assertIn("Cargo.toml", self.text)

    def test_actions_pinned_to_full_sha(self):
        uses = [
            m.group(1)
            for line in self.text.splitlines()
            if (m := SHA_USES.match(line))
        ]
        self.assertTrue(uses, "expected at least one uses: step")
        for ref in uses:
            self.assertRegex(ref, FULL_SHA, f"action not pinned to 40-char sha: {ref}")

    def test_concurrency_and_least_privilege(self):
        self.assertIn("cancel-in-progress: false", self.text)
        # top-level permissions must be read-only (write belongs only on publish)
        top = self.text.split("\njobs:", 1)[0]
        self.assertIn("contents: read", top)
        self.assertNotIn("contents: write", top)

    def test_no_workflow_level_secrets_or_local_paths(self):
        top = self.text.split("\njobs:", 1)[0]
        self.assertNotIn("secrets.", top, "scope secrets to individual steps, not workflow env")
        self.assertIsNone(LOCAL_PATH.search(self.text), "workflow must not contain local home paths")

    def test_mise_deterministic_and_scoped(self):
        self.assertIn('MISE_AUTO_INSTALL: "0"', self.text)
        self.assertIn("install_args: rust", self.text)

    def test_uses_gh_release_and_checksums(self):
        self.assertNotIn("softprops/action-gh-release", self.text)
        self.assertIn("gh release create", self.text)
        self.assertIn("SHA256SUMS", self.text)

    def test_cargo_build_locked_remapped_and_stripped(self):
        # build flags live either in release.yml or in the forge-portable Makefile it invokes
        build_surface = self.text if "cargo build" in self.text else self.makefile
        self.assertIn("cargo build", build_surface)
        self.assertIn("--locked", build_surface)
        self.assertIn("--remap-path-prefix", build_surface)
        self.assertIn("strip = true", self.cargo_toml)

    def test_linux_musl_targets_and_reap_packaging(self):
        for target in LINUX_MUSL_TARGETS:
            self.assertIn(target, self.text)
        packaging = self.text + "\n" + self.makefile
        self.assertIn(".tar.gz", packaging)
        self.assertIn("link-self-contained=yes", packaging)
        # do not ship duplicate bare binaries alongside .tar.gz for the same arch,
        # which causes `reap install github.com/khimaros/raiden` to fail with a 2-asset match
        self.assertNotIn("linux-musl\"", self.makefile)
        install_sh = INSTALL_SH.read_text(encoding="utf-8")
        self.assertIn("SHA256SUMS", install_sh)
        self.assertIn(".tar.gz", install_sh)

    def test_release_notes_template_and_publish_wiring(self):
        self.assertTrue(RELEASE_NOTES.is_file(), ".github/release-notes.md is required")
        notes = RELEASE_NOTES.read_text(encoding="utf-8")
        self.assertTrue(notes.isascii(), ".github/release-notes.md must be ASCII only")
        self.assertIsNone(LOCAL_PATH.search(notes), "release notes must not contain local home paths")
        self.assertIn("## install", notes)
        self.assertIn("reap install github.com/khimaros/raiden", notes)
        self.assertIn("SHA256SUMS", notes)
        self.assertIn("## quick start", notes)

        publish = self.text.split("\n  publish:", 1)[1]
        self.assertIn("actions/checkout@", publish, "publish job must checkout .github/release-notes.md")
        self.assertIn(".github/release-notes.md", publish)
        self.assertIn('--notes "$(cat .github/release-notes.md)" --generate-notes', publish)

    def test_mise_pins_exact_versions(self):
        mise_text = MISE_TOML.read_text(encoding="utf-8")
        self.assertNotIn('"latest"', mise_text, "pin exact verified versions in mise.toml")

    def test_makefile_canonical_targets_and_deps(self):
        for target in ("build", "lint", "test", "test-e2e", "precommit", "bump", "release", "clean", "clean-intermediates"):
            self.assertRegex(self.makefile, rf"(?m)^{re.escape(target)}:", f"missing target {target}")
        self.assertRegex(self.makefile, r"(?m)^release:.*\bpackage\b.*\bchecksums\b")
        self.assertRegex(self.makefile, r"(?m)^precommit:.*\blint\b.*\bbuild\b.*\btest\b")

    def test_uses_cargo_pkg_version_without_build_rs_override(self):
        self.assertFalse(BUILD_RS.exists(), "do not override version with build.rs git-describe")
        cli_text = CLI_RS.read_text(encoding="utf-8")
        self.assertNotIn("APP_VERSION", cli_text)
        self.assertRegex(cli_text, r"(?m)^\s*version,\s*$")

    def test_make_bump_wired_and_file_only(self):
        self.assertRegex(self.makefile, r"(?m)^bump:")
        self.assertIn("scripts/bump.py", self.makefile)
        self.assertTrue(BUMP_SCRIPT.is_file(), "scripts/bump.py required for make bump")
        bump_text = BUMP_SCRIPT.read_text(encoding="utf-8")
        self.assertTrue(bump_text.isascii(), "scripts/bump.py must be ASCII only")
        self.assertNotIn("subprocess", bump_text, "bump.py must patch Cargo.lock directly without cargo")

    def test_bump_version_math_and_file_update(self):
        self.assertTrue(BUMP_SCRIPT.is_file(), "scripts/bump.py required for make bump")
        bump = load_bump_module()
        self.assertEqual(bump.compute_next_version("0.12.1", "minor", None), "0.13.0")
        self.assertEqual(bump.compute_next_version("0.12.1", "patch", None), "0.12.2")
        self.assertEqual(bump.compute_next_version("0.12.1", "major", None), "1.0.0")
        self.assertEqual(bump.compute_next_version("0.12.1", "minor", "v2.3.4"), "2.3.4")

    def test_bump_patches_lockfile_with_empty_cargo_home(self):
        self.assertTrue(BUMP_SCRIPT.is_file(), "scripts/bump.py required for make bump")
        orig_lock = (REPO / "Cargo.lock").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            empty_cargo_home = pathlib.Path(tmp) / "empty-cargo-home"
            empty_cargo_home.mkdir()
            shutil.copy2(CARGO_TOML, root / "Cargo.toml")
            shutil.copy2(REPO / "Cargo.lock", root / "Cargo.lock")
            env = {**os.environ, "CARGO_HOME": str(empty_cargo_home)}
            res = subprocess.run(
                [sys.executable, str(BUMP_SCRIPT), "--root", str(root), "--version", "9.8.7"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"bump failed with empty CARGO_HOME: {res.stderr}")
            self.assertIn('version = "9.8.7"', (root / "Cargo.toml").read_text(encoding="utf-8"))
            new_lock = (root / "Cargo.lock").read_text(encoding="utf-8")
            self.assertIn('name = "raiden"\nversion = "9.8.7"\n', new_lock)
            # only the single local raiden version line in Cargo.lock should change
            diff_lines = [
                (a, b)
                for a, b in zip(orig_lock.splitlines(), new_lock.splitlines())
                if a != b
            ]
            self.assertEqual(len(diff_lines), 1)
            self.assertEqual(diff_lines[0][1], 'version = "9.8.7"')


if __name__ == "__main__":
    unittest.main()
