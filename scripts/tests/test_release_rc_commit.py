"""The stable-tag release candidate check in scripts/release.sh, against a fake origin.

Each test builds a bare repository as origin and a clone of it on main. Nothing here
reaches the network: origin is a local path, the clone's push URL is disabled, and a
fake gh on PATH fails, so check_ci only warns.
"""
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release.sh"
BASH = shutil.which("bash")
GIT = shutil.which("git")

CHANGELOG = textwrap.dedent("""\
    # Changelog

    ## [1.0.0] - 2026-12-01

    - Stable entry.
    """)


@unittest.skipIf(BASH is None or GIT is None, "bash and git are required")
class ReleaseCandidateCommitTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.origin = base / "origin.git"
        self.clone = base / "clone"
        bin_dir = base / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text("#!/bin/sh\nexit 1\n", newline="\n")
        gh.chmod(0o755)
        gitconfig = base / "gitconfig"
        gitconfig.write_text("", newline="\n")
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "GIT_CONFIG_GLOBAL": str(gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Release Test",
            "GIT_AUTHOR_EMAIL": "release-test@example.invalid",
            "GIT_COMMITTER_NAME": "Release Test",
            "GIT_COMMITTER_EMAIL": "release-test@example.invalid",
        }
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin), cwd=base)
        self.git("clone", "-q", str(self.origin), str(self.clone), cwd=base)
        self.git("remote", "set-url", "--push", "origin", "push-disabled")
        (self.clone / "CHANGELOG.md").write_text(CHANGELOG, newline="\n")
        self.first = self.commit("first")
        self.second = self.commit("second")
        self.publish()

    def git(self, *args, cwd=None):
        result = subprocess.run([GIT, *args], cwd=cwd or self.clone, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def publish(self, *tags):
        """Push main and tags to origin through its path; the push URL stays disabled."""
        self.git("push", "-q", str(self.origin), "HEAD:refs/heads/main",
                 *(f"refs/tags/{tag}" for tag in tags))
        self.git("fetch", "-q", "origin")

    def tag(self, name, commit, annotated=True):
        if annotated:
            self.git("tag", "-a", name, "-m", name, commit)
        else:
            self.git("tag", name, commit)
        self.publish(name)

    def run_function(self, call):
        return subprocess.run([BASH, "-c", f'source "{SCRIPT.as_posix()}" && {call}'],
                              cwd=self.clone, env=self.env, capture_output=True, text=True)

    def check(self, version, allow=0):
        return self.run_function(f'check_rc_commit "{version}" "{self.second}" {allow} && printf "\\n%s" "$RC_CHECK"')

    def test_rc_on_another_commit_fails_naming_both(self):
        self.tag("v1.0.0-rc.1", self.first)
        result = self.check("1.0.0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("v1.0.0-rc.1", result.stderr)
        self.assertIn(self.first, result.stderr)
        self.assertIn(self.second, result.stderr)
        self.assertIn("--allow-commit-after-rc", result.stderr)

    def test_override_passes_with_a_loud_warning(self):
        self.tag("v1.0.0-rc.1", self.first)
        result = self.check("1.0.0", allow=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreaterEqual(result.stdout.count("WARNING"), 3)
        self.assertIn(self.first, result.stdout)
        self.assertIn(self.second, result.stdout)
        self.assertIn("OVERRIDDEN", result.stdout.rsplit("\n", 1)[1])

    def test_rc_on_the_same_commit_passes_and_names_it(self):
        self.tag("v1.0.0-rc.1", self.second)
        result = self.check("1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("promotes v1.0.0-rc.1", result.stdout.rsplit("\n", 1)[1])

    def test_lightweight_rc_tag_is_compared_by_its_commit(self):
        self.tag("v1.0.0-rc.1", self.second, annotated=False)
        result = self.check("1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("promotes v1.0.0-rc.1", result.stdout)

    def test_highest_rc_is_chosen_by_number(self):
        # rc.10 sorts before rc.9 as text; the number decides.
        self.tag("v1.0.0-rc.9", self.second)
        self.tag("v1.0.0-rc.10", self.first)
        result = self.check("1.0.0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("v1.0.0-rc.10", result.stderr)
        self.tag("v1.0.0-rc.11", self.second)
        result = self.check("1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("promotes v1.0.0-rc.11", result.stdout)

    def test_other_versions_rc_tags_are_ignored(self):
        for name in ("v1.0.1-rc.1", "v11.0.0-rc.1", "v1.0.0-beta.1"):
            self.tag(name, self.first)
        result = self.check("1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no release candidate", result.stdout)

    def test_longer_version_with_the_same_prefix_is_ignored(self):
        # v1.0.10 starts with v1.0.1, and its higher N would win if the prefix matched.
        self.tag("v1.0.1-rc.1", self.second)
        self.tag("v1.0.10-rc.2", self.first)
        result = self.check("1.0.1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("promotes v1.0.1-rc.1", result.stdout.rsplit("\n", 1)[1])

    def test_override_without_a_mismatch_warns_it_has_no_effect(self):
        result = self.check("1.0.0", allow=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--allow-commit-after-rc has no effect", result.stdout)
        self.assertNotIn("OVERRIDDEN", result.stdout)
        self.tag("v1.0.0-rc.1", self.second)
        result = self.check("1.0.0", allow=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--allow-commit-after-rc has no effect", result.stdout)
        self.assertIn("promotes v1.0.0-rc.1", result.stdout.rsplit("\n", 1)[1])
        self.assertNotIn("WARNING", result.stdout)

    def test_override_on_a_prerelease_warns_it_has_no_effect(self):
        result = self.check("1.1.0-beta.1", allow=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--allow-commit-after-rc has no effect", result.stdout)

    def test_no_rc_only_warns(self):
        result = self.check("1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warn", result.stdout)
        self.assertIn("no release candidate v1.0.0-rc.N was found", result.stdout)

    def test_prerelease_is_not_checked(self):
        self.tag("v1.1.0-rc.1", self.first)
        # An unreachable origin proves the check never asks it.
        self.git("remote", "set-url", "origin", str(self.origin.parent / "missing.git"))
        for version in ("1.1.0-rc.2", "1.1.0-beta.1", "1.1.0-alpha.1"):
            result = self.check(version)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "\n", version)

    def test_unreachable_origin_fails_rather_than_passing(self):
        self.git("remote", "set-url", "origin", str(self.origin.parent / "missing.git"))
        result = self.check("1.0.0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("could not list release candidates", result.stderr)

    def dry_run(self, *args):
        return self.run_function(f"main {' '.join(args)} --dry-run")

    def test_dry_run_summary_shows_the_result_and_shared_state(self):
        self.tag("v1.0.0-rc.1", self.second)
        result = self.dry_run("1.0.0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("  rc       promotes v1.0.0-rc.1", result.stdout)
        self.assertIn("GitHub Latest marker and the Hangar main page", result.stdout)
        self.assertIn("Modrinth description", result.stdout)
        self.assertIn("Nothing was tagged or pushed", result.stdout)
        self.assertEqual(self.git("ls-remote", "--tags", str(self.origin), "refs/tags/v1.0.0"), "")

    def test_dry_run_fails_on_mismatch_and_shows_the_override(self):
        self.tag("v1.0.0-rc.1", self.first)
        self.assertNotEqual(self.dry_run("1.0.0").returncode, 0)
        result = self.dry_run("1.0.0", "--allow-commit-after-rc")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"  rc       \S*OVERRIDDEN\S* by --allow-commit-after-rc")

    def test_dry_run_prerelease_has_no_rc_or_shared_state_lines(self):
        result = self.dry_run("1.0.0-rc.1")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("  rc   ", result.stdout)
        self.assertNotIn("GitHub Latest marker", result.stdout)

    def test_override_is_refused_with_resume(self):
        result = self.run_function("main 1.0.0 --resume hangar --candidate-run 5 --allow-commit-after-rc")
        self.assertEqual(result.returncode, 2)
        self.assertIn("only when cutting a tag", result.stderr)


if __name__ == "__main__":
    unittest.main()
