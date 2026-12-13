import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
PUBLISHER = ROOT / ".github" / "workflows" / "release.yml"
CANDIDATE = ROOT / ".github" / "workflows" / "release-candidate.yml"
SCRIPT = ROOT / "scripts" / "release.sh"
SPEC = importlib.util.spec_from_file_location("release_candidate", ROOT / "scripts" / "release-candidate.py")
release_candidate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_candidate)
# See test_release_script.py: a bare "bash" on Windows can resolve to WSL.
BASH = shutil.which("bash")

# Tag, then the (version, Modrinth channel, Hangar channel, prerelease) every copy must agree on.
TAGS = {
    "v1.0.0": ("1.0.0", "release", "Release", "false"),
    "v10.2.3": ("10.2.3", "release", "Release", "false"),
    "v1.0.0-rc.1": ("1.0.0-rc.1", "beta", "Beta", "true"),
    "v1.0.1-rc.2": ("1.0.1-rc.2", "beta", "Beta", "true"),
    "v0.3.0-beta.1": ("0.3.0-beta.1", "beta", "Beta", "true"),
    "v1.1.0-alpha.4": ("1.1.0-alpha.4", "alpha", "Alpha", "true"),
}


def case_block(text, variable, after=""):
    match = re.search(rf'{after}case "\${variable}" in\n(.*?)\n\s*esac', text, re.S)
    return [line.strip() for line in match.group(1).splitlines()]


def run_block(text, step):
    """The literal `run: |` script of the named workflow step, dedented."""
    match = re.search(rf"- name: {re.escape(step)}\n(.*?)\n\s+run: \|\n(.*?)\n(?=\s+- name: |\S)", text, re.S)
    return match.group(1), textwrap.dedent(match.group(2))


def job_env(text, job):
    """The job-level `env:` mapping lines of the named workflow job."""
    match = re.search(rf"\n  {re.escape(job)}:\n(.*?)(?=\n  [\w-]+:\n|\Z)", text, re.S)
    env = re.search(r"\n    env:\n((?:      .*\n?)+)", match.group(1))
    return [line.strip() for line in env.group(1).splitlines()]


def step_body(text, step):
    match = re.search(rf"- name: {re.escape(step)}\n(.*?)\n(?=\s+- name: |\S)", text, re.S)
    return match.group(1)


class ChannelMappingSourceTest(unittest.TestCase):
    def test_workflow_case_blocks_are_identical(self):
        publisher = case_block(PUBLISHER.read_text(), "VERSION")
        candidate = case_block(CANDIDATE.read_text(), "VERSION")
        self.assertEqual(publisher, candidate)
        self.assertEqual(len(publisher), 3)

    def test_release_candidate_maps_stable_and_pre_release_tags(self):
        for tag, (version, channel, hangar, _) in TAGS.items():
            with self.subTest(tag=tag):
                self.assertEqual(release_candidate.release(tag), (version, channel, hangar))

    def test_release_script_summary_names_the_same_channels(self):
        blocks = case_block(SCRIPT.read_text(), "version", r"local channel\n\s*")
        self.assertEqual(len(blocks), 3)
        parsed = {}
        for line in blocks:
            pattern, channel, github, modrinth, hangar = re.fullmatch(
                r'(\S+)\) channel="(\w+) \((GitHub .+?)[,;] Modrinth (\w+), Hangar (\w+)\)" ;;', line).groups()
            parsed[pattern] = (channel, modrinth, hangar, "pre-release" in github)
        self.assertEqual(parsed, {
            "*-alpha.*": ("alpha", "alpha", "Alpha", True),
            "*-beta.*|*-rc.*": ("beta", "beta", "Beta", True),
            "*": ("release", "release", "Release", False),
        })
        # The patterns themselves must be the workflow's, in the same order.
        workflow = [line.split(")")[0] for line in case_block(PUBLISHER.read_text(), "VERSION")]
        self.assertEqual(list(parsed), workflow)

    def test_modrinth_version_type_is_the_planned_channel(self):
        text = PUBLISHER.read_text()
        self.assertIn("channel: ${{ steps.vars.outputs.channel }}", text)
        self.assertIn("version-type: ${{ needs.plan.outputs.channel }}", step_body(text, "Publish Modrinth if absent"))
        self.assertEqual(text.count("version-type:"), 1)

    def test_hangar_publish_channel_is_the_planned_hangar_channel(self):
        # build.gradle.kts falls back to Release without the property, so a missing flag or
        # a job env pointed at the Modrinth channel would publish pre-releases as Release.
        text = PUBLISHER.read_text()
        self.assertIn('-PhangarChannel="$HANGAR_CHANNEL"', step_body(text, "Publish Hangar if absent"))
        self.assertIn("HANGAR_CHANNEL: ${{ needs.plan.outputs.hangar_channel }}", job_env(text, "publish-hangar"))
        self.assertIn("hangar_channel: ${{ steps.vars.outputs.hangar_channel }}", text)


@unittest.skipIf(BASH is None, "bash is not available")
class ChannelMappingShellTest(unittest.TestCase):
    def setUp(self):
        # Workflow shell runs with no tokens and a failing gh first on PATH, so an edit to
        # `command gh` or an added network call can never reach a real service from here.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        stub = Path(temp.name, "gh")
        stub.write_text("#!/bin/sh\necho 'gh is stubbed out in this test' >&2\nexit 97\n", newline="\n")
        stub.chmod(0o755)
        self.path = os.pathsep.join([temp.name, os.environ.get("PATH", "")])

    def bash(self, script, **env):
        base = {"PATH": self.path, "LC_ALL": "C"}
        if "SYSTEMROOT" in os.environ:
            base["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        result = subprocess.run([BASH, "-c", script], capture_output=True, text=True, env={**base, **env})
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_helper_has_no_tokens_and_no_real_gh(self):
        with patch.dict(os.environ, {"GH_TOKEN": "leak", "GITHUB_TOKEN": "leak"}):
            self.assertEqual(self.bash('echo "${GH_TOKEN-}${GITHUB_TOKEN-}"').strip(), "")
        result = subprocess.run([BASH, "-c", "command gh release list"], capture_output=True, text=True,
                                env={"PATH": self.path})
        self.assertEqual(result.returncode, 97)

    def test_workflow_case_agrees_with_release_candidate(self):
        block = "\n".join(case_block(PUBLISHER.read_text(), "VERSION"))
        script = f'VERSION="${{TAG#v}}"\ncase "$VERSION" in\n{block}\nesac\necho "$VERSION $CHANNEL $HANGAR $PRE"'
        for tag, expected in TAGS.items():
            with self.subTest(tag=tag):
                self.assertEqual(self.bash(script, TAG=tag).split(), list(expected))
                self.assertEqual(release_candidate.release(tag), expected[:3])

    def test_release_script_case_agrees_with_workflow(self):
        block = "\n".join(case_block(SCRIPT.read_text(), "version", r"local channel\n\s*"))
        script = f'case "$version" in\n{block}\nesac\necho "${{channel%% *}}"'
        for tag, (version, channel, _, _) in TAGS.items():
            with self.subTest(tag=tag):
                self.assertEqual(self.bash(script, version=version).strip(), channel)

    def test_prerelease_flag_only_when_planned_true(self):
        header, body = run_block(PUBLISHER.read_text(), "Publish GitHub release if absent")
        self.assertIn("PRERELEASE: ${{ needs.plan.outputs.prerelease }}", header)
        stub = 'gh() { printf "%s\\n" "$@"; }\n'
        for value, flagged in (("true", True), ("false", False), ("", False), ("TRUE", False)):
            with self.subTest(prerelease=value):
                args = self.bash(stub + body, PRERELEASE=value, TAG="v1.0.0", VERSION="1.0.0").splitlines()
                self.assertEqual("--prerelease" in args, flagged)
                self.assertIn("--latest=false", args)
                self.assertEqual(args[:3], ["release", "create", "v1.0.0"])


if __name__ == "__main__":
    unittest.main()
