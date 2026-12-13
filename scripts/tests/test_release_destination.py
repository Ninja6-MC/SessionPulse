import importlib.util
import base64
import copy
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "release-destination.py"
SPEC = importlib.util.spec_from_file_location("release_destination", SCRIPT)
destination = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(destination)
HANGAR_SESSION = destination.hangar_session

MANIFEST = {"candidate_id": "52-1-aaaaaaaaaaaa", "source_sha": "a" * 40, "tag": "v1.2.3-rc.1",
            "version": "1.2.3-rc.1", "channel": "beta", "files": {"SessionPulse-1.2.3-rc.1.jar": hashlib.sha256(b"candidate").hexdigest()}}


class ReleaseDestinationTest(unittest.TestCase):
    def setUp(self):
        tokens = patch.dict(destination.os.environ, {"MODRINTH_TOKEN": "test-token"})
        tokens.start()
        self.addCleanup(tokens.stop)
        session = patch.object(destination, "hangar_session", return_value={"Authorization": "HangarAuth test-session"})
        session.start()
        self.addCleanup(session.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        (self.directory / "release-notes.md").write_text("Notes\n")

    def modrinth_version(self, status="listed"):
        return {"id": "version-id", "project_id": "project-id", "status": status,
                "version_number": "1.2.3-rc.1", "version_type": "beta", "changelog": "Notes",
                "files": [{"filename": "SessionPulse-1.2.3-rc.1.jar", "url": "https://cdn.modrinth.com/file.jar",
                           "hashes": {"sha1": hashlib.sha1(b"candidate").hexdigest(), "sha512": hashlib.sha512(b"candidate").hexdigest()}}]}

    def hangar_version(self, visibility="public"):
        return {"name": "1.2.3-rc.1", "visibility": visibility, "channel": {"name": "Beta"}, "description": "Notes",
                "downloads": {"PAPER": {"fileInfo": {"name": "SessionPulse-1.2.3-rc.1.jar",
                                                       "sha256Hash": MANIFEST["files"]["SessionPulse-1.2.3-rc.1.jar"]},
                                       "downloadUrl": "https://hangarcdn.papermc.io/file.jar"}}}

    @patch.object(destination.urllib.request, "urlopen")
    def test_hangar_auth_failure_never_exposes_key_or_url(self, urlopen):
        secret = "credential-never-log-this"
        urlopen.side_effect = destination.urllib.error.URLError("https://hangar.papermc.io/api/v1/authenticate?apiKey=" + secret)
        with patch.dict(destination.os.environ, {"HANGAR_API_TOKEN": secret}):
            with self.assertRaises(ValueError) as error:
                HANGAR_SESSION()
        self.assertEqual(str(error.exception), "Hangar authentication failed")
        self.assertNotIn(secret, str(error.exception))

    @patch.object(destination.urllib.request, "urlopen")
    def test_hangar_auth_returns_header_without_exposing_key(self, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(b'{"token":"test-jwt","expiresIn":3600}')
        with patch.dict(destination.os.environ, {"HANGAR_API_TOKEN": "test-key"}):
            self.assertEqual(HANGAR_SESSION(), {"Authorization": "HangarAuth test-jwt"})
        self.assertEqual(urlopen.call_args.args[0].get_method(), "POST")

    @patch.object(destination.subprocess, "check_output")
    def test_origin_tag_resolves_annotated_commit_and_rejects_missing(self, check_output):
        check_output.return_value = "a" * 40 + "\trefs/tags/v1.2.3\n" + "b" * 40 + "\trefs/tags/v1.2.3^{}\n"
        self.assertEqual(destination.tag_sha("v1.2.3"), "b" * 40)
        check_output.return_value = ""
        with self.assertRaisesRegex(ValueError, "missing"):
            destination.tag_sha("v1.2.3")

    @patch.object(destination, "github")
    @patch.object(destination, "tag_sha", return_value="b" * 40)
    @patch.object(destination.candidate, "verify", return_value={"source_sha": "a" * 40})
    @patch.object(destination.candidate, "check_evidence")
    def test_moved_tag_stops_before_destination_lookup(self, check_evidence, verify, tag_sha, github):
        args = ["release-destination.py", "github", "--directory", str(self.directory),
                "--evidence", "evidence.json", "--tag", "v1.2.3", "--sha", "a" * 40,
                "--run-id", "52", "--attempt", "1"]
        with patch.object(destination.sys, "argv", args):
            with self.assertRaisesRegex(ValueError, "no longer points"):
                destination.main()
        github.assert_not_called()

    def cli(self, *extra):
        return ["release-destination.py", *extra, "--directory", str(self.directory),
                "--evidence", "evidence.json", "--tag", MANIFEST["tag"], "--sha", MANIFEST["source_sha"],
                "--run-id", "52", "--attempt", "1"]

    @patch.object(destination, "hangar", return_value="absent")
    @patch.object(destination, "modrinth", return_value="absent")
    @patch.object(destination, "tag_sha", return_value="a" * 40)
    @patch.object(destination.candidate, "verify", return_value=MANIFEST)
    @patch.object(destination.candidate, "check_evidence")
    def test_cli_passes_dispatch_attestation_and_public_mode(self, check_evidence, verify, tag_sha, modrinth, hangar):
        with patch.dict(destination.os.environ, {"GITHUB_REPOSITORY": "Ninja6-MC/SessionPulse"}):
            with patch.object(destination.sys, "argv", self.cli("modrinth", "--project", "sessionpulse")):
                destination.main()
            modrinth.assert_called_with(MANIFEST, "sessionpulse", self.directory, False, False)
            with patch.object(destination.sys, "argv", self.cli("modrinth", "--project", "sessionpulse",
                                                                "--absence-confirmed", "--public-only")):
                destination.main()
            modrinth.assert_called_with(MANIFEST, "sessionpulse", self.directory, True, True)
            with patch.object(destination.sys, "argv", self.cli("hangar", "--project", "SessionPulse", "--absence-confirmed")):
                destination.main()
            hangar.assert_called_with(MANIFEST, "SessionPulse", self.directory, True, False)

    @patch.object(destination, "hangar_ready")
    @patch.object(destination, "modrinth_ready")
    @patch.object(destination, "hangar")
    @patch.object(destination, "modrinth")
    @patch.object(destination, "tag_sha", return_value="a" * 40)
    @patch.object(destination.candidate, "verify", return_value=MANIFEST)
    @patch.object(destination.candidate, "check_evidence")
    def test_credential_preflight_never_reads_destination_state(self, check_evidence, verify, tag_sha, modrinth,
                                                                hangar, modrinth_ready, hangar_ready):
        with patch.dict(destination.os.environ, {"GITHUB_REPOSITORY": "Ninja6-MC/SessionPulse"}):
            with patch.object(destination.sys, "argv", self.cli("modrinth", "--project", "sessionpulse", "--credentials-only")):
                destination.main()
            with patch.object(destination.sys, "argv", self.cli("hangar", "--project", "SessionPulse", "--credentials-only")):
                destination.main()
            for invalid in (("--absence-confirmed",), ("--require-complete",), ("--public-only",)):
                with patch.object(destination.sys, "argv", self.cli("modrinth", "--project", "sessionpulse",
                                                                    "--credentials-only", *invalid)):
                    with self.assertRaises(ValueError):
                        destination.main()
        modrinth_ready.assert_called_once_with("sessionpulse")
        hangar_ready.assert_called_once_with(MANIFEST, "SessionPulse", "Ninja6-MC")
        modrinth.assert_not_called()
        hangar.assert_not_called()

    @patch.object(destination, "request")
    def test_modrinth_credentials_need_token_and_approved_project(self, request):
        request.side_effect = [(200, []), (200, {"id": "p", "status": "approved"})]
        destination.modrinth_ready("sessionpulse")
        self.assertEqual(request.call_args_list[0].args[1], {"Authorization": "test-token"})
        with patch.dict(destination.os.environ, {"MODRINTH_TOKEN": ""}):
            with self.assertRaisesRegex(ValueError, "requires the release environment token"):
                destination.modrinth_ready("sessionpulse")

    @patch.object(destination.subprocess, "run")
    def test_github_retry_verifies_downloads_and_rejects_changed_bytes(self, run):
        jar = "SessionPulse-1.2.3-rc.1.jar"
        checksum = jar + ".sha256"
        body = "Notes\n\nRequires Java 21.\n"
        (self.directory / "release-body.md").write_text(body)
        manifest = {**MANIFEST, "tag": "v1.2.3-rc.1", "files": {
            jar: hashlib.sha256(b"candidate").hexdigest(), checksum: hashlib.sha256(b"checksum").hexdigest()}}
        release = {"tag_name": manifest["tag"], "prerelease": True, "draft": False,
                   "body": body, "assets": [{"name": jar}, {"name": checksum}]}
        conflicting = False

        def command(args, **kwargs):
            if args[:2] == ["gh", "api"]:
                return subprocess.CompletedProcess(args, 0, json.dumps(release), "")
            directory = Path(args[args.index("--dir") + 1])
            name = args[args.index("--pattern") + 1]
            data = b"different" if conflicting else b"candidate" if name == jar else b"checksum"
            (directory / name).write_bytes(data)
            return subprocess.CompletedProcess(args, 0, b"", b"")

        run.side_effect = command
        self.assertEqual(destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse"), "complete")
        conflicting = True
        with self.assertRaisesRegex(ValueError, "differs"):
            destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse")

    @patch.object(destination.subprocess, "run")
    def test_stable_github_release_that_is_not_latest_is_complete(self, run):
        jar = "SessionPulse-1.0.1.jar"
        checksum = jar + ".sha256"
        body = "Notes\n\nRequires Java 21.\n"
        (self.directory / "release-body.md").write_text(body)
        manifest = {**MANIFEST, "tag": "v1.0.1", "version": "1.0.1", "channel": "release", "files": {
            jar: hashlib.sha256(b"candidate").hexdigest(), checksum: hashlib.sha256(b"checksum").hexdigest()}}
        release = {"id": 7, "tag_name": "v1.0.1", "prerelease": False, "draft": False,
                   "body": body, "assets": [{"name": jar}, {"name": checksum}]}
        calls = []

        def command(args, **kwargs):
            calls.append(args)
            if args[:2] == ["gh", "api"]:
                if args[2].endswith("/releases/latest"):
                    return subprocess.CompletedProcess(args, 0, json.dumps({"id": 9, "tag_name": "v1.1.0"}), "")
                return subprocess.CompletedProcess(args, 0, json.dumps(release), "")
            directory = Path(args[args.index("--dir") + 1])
            name = args[args.index("--pattern") + 1]
            (directory / name).write_bytes(b"candidate" if name == jar else b"checksum")
            return subprocess.CompletedProcess(args, 0, b"", b"")

        run.side_effect = command
        # A stable hotfix below a newer stable, or one created with --latest=false before
        # shared-state marked it, is still a complete GitHub destination.
        self.assertEqual(destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse"), "complete")
        self.assertFalse(any("releases/latest" in " ".join(map(str, call)) for call in calls))
        release["prerelease"] = True
        with self.assertRaisesRegex(ValueError, "metadata conflicts"):
            destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse")

    @patch.object(destination.subprocess, "run")
    def test_github_absence_and_partial_asset_upload(self, run):
        manifest = {**MANIFEST, "tag": "v1.2.3-rc.1"}
        missing = subprocess.CompletedProcess([], 1, "", "HTTP 404")
        run.side_effect = [missing, subprocess.CompletedProcess([], 0, json.dumps([{"tag_name": "v1.2.2"}]), "")]
        self.assertEqual(destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse"), "absent")
        run.side_effect = [missing, subprocess.CompletedProcess([], 0, json.dumps([{"tag_name": manifest["tag"], "draft": True}]), "")]
        with self.assertRaisesRegex(ValueError, "draft GitHub release"):
            destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse")
        run.side_effect = None
        (self.directory / "release-body.md").write_text("Notes")
        release = {"tag_name": manifest["tag"], "prerelease": True, "draft": False,
                   "body": "Notes", "assets": []}
        run.return_value = subprocess.CompletedProcess([], 0, json.dumps(release), "")
        with self.assertRaisesRegex(ValueError, "inventory"):
            destination.github(self.directory, manifest, "Ninja6-MC/SessionPulse")

    @patch.object(destination, "request")
    def test_modrinth_omitted_version_needs_this_dispatch_attestation(self, request):
        request.return_value = (200, [{"version_number": "1.2.2"}])
        with self.assertRaisesRegex(ValueError, "modrinth_absence_confirmed=true"):
            destination.modrinth(MANIFEST, "sessionpulse", self.directory)
        self.assertEqual(destination.modrinth(MANIFEST, "sessionpulse", self.directory, confirmed=True), "absent")

    @patch.object(destination, "request")
    def test_public_only_lookup_sends_no_token(self, request):
        request.return_value = (200, [])
        with patch.dict(destination.os.environ, {"MODRINTH_TOKEN": ""}):
            with self.assertRaisesRegex(ValueError, "absence_confirmed"):
                destination.modrinth(MANIFEST, "sessionpulse", self.directory, anonymous=True)
        self.assertEqual(request.call_args.args[1], {})
        request.return_value = (404, None)
        with patch.object(destination, "hangar_session") as session:
            with self.assertRaisesRegex(ValueError, "hangar_absence_confirmed=true"):
                destination.hangar(MANIFEST, "SessionPulse", self.directory, anonymous=True)
            session.assert_not_called()
        self.assertEqual(request.call_args.args[1], {})

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_attestation_is_needed_only_when_absent(self, request, urlopen):
        urlopen.return_value.__enter__.side_effect = lambda: io.BytesIO(b"candidate")
        version = self.modrinth_version()
        request.side_effect = lambda url, headers=None: (200, [version]) if url.endswith("/version") else (200, version)
        self.assertEqual(destination.modrinth(MANIFEST, "sessionpulse", self.directory, confirmed=False), "complete")
        self.assertEqual(destination.modrinth(MANIFEST, "sessionpulse", self.directory, confirmed=True), "complete")
        request.side_effect = None
        request.return_value = (200, self.hangar_version())
        self.assertEqual(destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory), "complete")
        with self.assertRaisesRegex(ValueError, "does not prove it is absent"):
            destination.attested_absence("hangar", False)
        self.assertEqual(destination.attested_absence("hangar", True), "absent")

    @patch.object(destination, "request")
    def test_preflight_requires_anonymous_modrinth_project(self, request):
        request.return_value = (404, None)
        with self.assertRaisesRegex(ValueError, "not anonymously accessible"):
            destination.require_public_modrinth_project("sessionpulse")
        request.return_value = (200, {"id": "project-id", "status": "approved"})
        destination.require_public_modrinth_project("sessionpulse")
        self.assertEqual(request.call_args.args[0], "https://api.modrinth.com/v2/project/sessionpulse")

    @patch.object(destination, "request")
    def test_preflight_rejects_every_nonapproved_modrinth_project_status(self, request):
        for status in ("archived", "rejected", "draft", "unlisted", "processing", "withheld",
                       "scheduled", "private", "unknown", "future-status", None, True, ["approved"]):
            with self.subTest(status=status):
                request.return_value = (200, {"id": "project-id", "status": status,
                                               "requested_status": "approved"})
                with self.assertRaisesRegex(ValueError, "project is not approved"):
                    destination.require_public_modrinth_project("sessionpulse")
        request.return_value = (200, {"id": "project-id", "requested_status": "approved"})
        with self.assertRaisesRegex(ValueError, "project is not approved"):
            destination.require_public_modrinth_project("sessionpulse")

    @patch.object(destination, "request")
    def test_preflight_rejects_malformed_anonymous_project_responses(self, request):
        for response in ((404, None), (403, {}), (200, []), (200, {}),
                         (200, {"status": "approved"}), (200, {"id": "", "status": "approved"})):
            with self.subTest(response=response):
                request.return_value = response
                with self.assertRaisesRegex(ValueError, "not anonymously accessible"):
                    destination.require_public_modrinth_project("sessionpulse")

    @patch.object(destination, "tag_sha", return_value="a" * 40)
    @patch.object(destination.candidate, "verify", return_value=MANIFEST)
    @patch.object(destination.candidate, "check_evidence")
    @patch.object(destination, "modrinth")
    @patch.object(destination, "request", return_value=(200, {"id": "project-id", "status": "withheld"}))
    def test_cli_preflight_rejects_withheld_project_for_new_upload_and_retry(self, request, modrinth,
                                                                          check_evidence, verify, tag_sha):
        args = ["release-destination.py", "modrinth", "--project", "sessionpulse",
                "--directory", str(self.directory), "--evidence", "evidence.json",
                "--tag", MANIFEST["tag"], "--sha", MANIFEST["source_sha"],
                "--run-id", "52", "--attempt", "1", "--require-public-project"]
        for state in ("absent", "complete"):
            with self.subTest(state=state), patch.object(destination.sys, "argv", args):
                modrinth.return_value = state
                with self.assertRaisesRegex(ValueError, "project is not approved"):
                    destination.main()

    @patch.object(destination.time, "sleep")
    @patch.object(destination, "modrinth")
    def test_postupload_missing_version_retries_but_never_returns_absent_success(self, modrinth, sleep):
        modrinth.side_effect = ["absent", "complete"]
        self.assertEqual(destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2), "complete")
        sleep.assert_called_once_with(20)
        modrinth.side_effect = ["absent"] * 3
        with self.assertRaises(destination.ModrinthVisibilityPending):
            destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2)

    @patch.object(destination.time, "sleep")
    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_final_download_retries_only_missing_anonymous_version(self, request, urlopen, sleep):
        version = self.modrinth_version()
        request.side_effect = [(200, [version]), (404, None), (200, [version]), (200, version)]
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"candidate")
        self.assertEqual(destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2), "complete")
        sleep.assert_called_once_with(20)
        for public in ((200, {**version, "changelog": "wrong"}), (200, [])):
            request.side_effect = [(200, [version]), public]
            sleep.reset_mock()
            with self.assertRaisesRegex(ValueError, "matching metadata"):
                destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2)
            sleep.assert_not_called()
        request.side_effect = [(200, [version]), (200, version)]
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"wrong")
        with self.assertRaisesRegex(ValueError, "bytes conflict"):
            destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2)
        sleep.assert_not_called()

    @patch.object(destination.time, "sleep")
    @patch.object(destination, "request")
    def test_visibility_retries_exhaust_and_do_not_mask_auth_or_version_conflicts(self, request, sleep):
        version = self.modrinth_version()
        request.side_effect = [(200, [version]), (404, None)] * 3
        with self.assertRaises(destination.ModrinthVisibilityPending):
            destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2)
        self.assertEqual(sleep.call_count, 2)
        for response in ((401, None), (200, [self.modrinth_version("draft")]),
                         (200, [{**version, "changelog": "wrong"}])):
            request.side_effect = [response]
            sleep.reset_mock()
            with self.assertRaises(ValueError):
                destination.verify_modrinth_download(MANIFEST, "sessionpulse", self.directory, 2)
            sleep.assert_not_called()

    @patch.object(destination, "request")
    def test_hangar_target_requires_expected_project_and_channel(self, request):
        manifest = {**MANIFEST, "hangar_channel": "Beta"}
        project = {"id": 7083, "namespace": {"owner": "Ninja6-MC", "slug": "SessionPulse"},
                   "visibility": "public"}
        channels = [{"name": "Release", "projectId": 7083}, {"name": "Beta", "projectId": 7083}]
        request.side_effect = [(200, project), (200, channels)]
        self.assertEqual(destination.require_hangar_target(manifest, "SessionPulse", "Ninja6-MC"), 7083)
        self.assertEqual(request.call_args_list[0].args[0],
                         "https://hangar.papermc.io/api/v1/projects/Ninja6-MC/SessionPulse")
        self.assertEqual(request.call_args_list[1].args[0],
                         "https://hangar.papermc.io/api/internal/channels/7083")
        for invalid in (
            (404, None),
            (200, {**project, "namespace": {"owner": "Other", "slug": "SessionPulse"}}),
            (200, {**project, "namespace": {"owner": "Ninja6-MC", "slug": "Other"}}),
        ):
            with self.subTest(project=invalid):
                request.side_effect = [invalid]
                with self.assertRaisesRegex(ValueError, "does not match"):
                    destination.require_hangar_target(manifest, "SessionPulse", "Ninja6-MC")
        for invalid_channels in ([{"name": "Release", "projectId": 7083}],
                                 [{"name": "Beta", "projectId": 9999}]):
            with self.subTest(channels=invalid_channels):
                request.side_effect = [(200, project), (200, invalid_channels)]
                with self.assertRaisesRegex(ValueError, "has no Beta channel"):
                    destination.require_hangar_target(manifest, "SessionPulse", "Ninja6-MC")

    @patch.object(destination, "request")
    def test_hangar_upload_access_checks_key_bits_and_project_permissions(self, request):
        def session(bits):
            payload = base64.urlsafe_b64encode(json.dumps({"permissions": bin(bits)[2:]}).encode()).decode().rstrip("=")
            return {"Authorization": "HangarAuth header." + payload + ".signature"}

        both = (1 << 9) | (1 << 12)
        with patch.object(destination, "hangar_session", return_value=session(both)):
            request.return_value = (200, {"result": True})
            destination.require_hangar_upload_access(7083)
            self.assertIn("project=7083", request.call_args.args[0])
            self.assertIn("permissions=create_version", request.call_args.args[0])
            self.assertIn("permissions=edit_page", request.call_args.args[0])
            request.return_value = (200, {"result": False})
            with self.assertRaisesRegex(ValueError, "owner lacks"):
                destination.require_hangar_upload_access(7083)
        with patch.object(destination, "hangar_session", return_value=session(1 << 12)):
            request.reset_mock()
            with self.assertRaisesRegex(ValueError, "needs create_version and edit_page"):
                destination.require_hangar_upload_access(7083)
            request.assert_not_called()

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_modrinth_matching_version_is_skipped(self, request, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"candidate")
        version = self.modrinth_version()
        request.side_effect = [(200, [version]), (200, version)]
        self.assertEqual(destination.modrinth(MANIFEST, "sessionpulse", self.directory), "complete")
        self.assertEqual(len(request.call_args_list[-1].args), 1)

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_modrinth_conflicting_hash_stops_retry(self, request, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"different")
        version = self.modrinth_version()
        request.side_effect = [(200, [version]), (200, version)]
        with self.assertRaisesRegex(ValueError, "conflict"):
            destination.modrinth(MANIFEST, "sessionpulse", self.directory)

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_hangar_matching_version_skips_and_conflict_stops(self, request, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"candidate")
        version = self.hangar_version()
        request.return_value = (200, version)
        self.assertEqual(destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory), "complete")
        version["downloads"]["PAPER"]["fileInfo"]["sha256Hash"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "conflicts"):
            destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)
        request.return_value = (404, None)
        with self.assertRaisesRegex(ValueError, "hangar_absence_confirmed=true"):
            destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)
        self.assertEqual(destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory, True), "absent")

    def stable(self, version):
        """The stable 1.0.0 candidate, its manifest and its existing Modrinth or Hangar entry."""
        (self.directory / "release-notes.md").write_text("Notes\n")
        jar = "SessionPulse-1.0.0.jar"
        manifest = {**MANIFEST, "tag": "v1.0.0", "version": "1.0.0", "channel": "release", "hangar_channel": "Release",
                    "files": {jar: hashlib.sha256(b"candidate").hexdigest()}}
        version = copy.deepcopy(version)
        version["version_number" if "version_number" in version else "name"] = "1.0.0"
        if "files" in version:
            version["version_type"] = "release"
            version["files"][0]["filename"] = jar
        else:
            version["channel"]["name"] = "Release"
            version["downloads"]["PAPER"]["fileInfo"]["name"] = jar
        return manifest, version

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_stable_modrinth_release_is_complete_and_a_beta_type_conflicts(self, request, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"candidate")
        manifest, version = self.stable(self.modrinth_version())
        request.side_effect = [(200, [version]), (200, version)]
        self.assertEqual(destination.modrinth(manifest, "sessionpulse", self.directory), "complete")
        for wrong in ("beta", "alpha"):
            with self.subTest(version_type=wrong):
                version["version_type"] = wrong
                request.side_effect = [(200, [version]), (200, version)]
                with self.assertRaisesRegex(ValueError, "conflicts with candidate"):
                    destination.modrinth(manifest, "sessionpulse", self.directory)
        # A beta candidate never matches a version published as a release either.
        version["version_type"] = "release"
        request.side_effect = [(200, [version]), (200, version)]
        with self.assertRaisesRegex(ValueError, "conflicts with candidate"):
            destination.modrinth({**manifest, "channel": "beta"}, "sessionpulse", self.directory)

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_stable_hangar_release_is_complete_and_a_beta_channel_conflicts(self, request, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"candidate")
        manifest, version = self.stable(self.hangar_version())
        request.return_value = (200, version)
        self.assertEqual(destination.hangar(manifest, "SessionPulse", self.directory), "complete")
        for wrong in ("Beta", "Alpha", "release"):
            with self.subTest(channel=wrong):
                version["channel"]["name"] = wrong
                with self.assertRaisesRegex(ValueError, "Hangar channel conflicts"):
                    destination.hangar(manifest, "SessionPulse", self.directory)
        version["channel"]["name"] = "Release"
        with self.assertRaisesRegex(ValueError, "Hangar channel conflicts"):
            destination.hangar({**manifest, "hangar_channel": "Beta"}, "SessionPulse", self.directory)

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_hangar_incidental_metadata_differences_do_not_block_public_candidate(self, request, urlopen):
        (self.directory / "release-notes.md").write_text("\nNotes\n\n")
        authenticated = self.hangar_version()
        authenticated["channel"].update({"color": "#yellow", "flags": ["a", "b"]})
        authenticated["pluginDependencies"] = {"PAPER": [{"name": "a"}, {"name": "b"}]}
        public = copy.deepcopy(authenticated)
        public["channel"].update({"color": "#orange", "flags": ["b", "a"]})
        public["pluginDependencies"]["PAPER"].reverse()
        public["platformDependencies"] = {"PAPER": ["26.3", "1.21.11"]}
        public["downloads"]["PAPER"]["downloadUrl"] = "https://hangarcdn.papermc.io/public.jar"
        request.side_effect = [(200, authenticated), (200, public)]
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"candidate")
        self.assertEqual(destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory), "complete")
        self.assertEqual(urlopen.call_args.args[0].full_url, "https://hangarcdn.papermc.io/public.jar")
        self.assertNotIn("Authorization", urlopen.call_args.args[0].headers)

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_hangar_essential_conflicts_stop_before_download_for_either_audience(self, request, urlopen):
        cases = (("name", "wrong", "version"), ("channel", {"name": "Alpha"}, "channel"),
                 ("description", "wrong", "release notes"), ("visibility", "hidden", "not public"),
                 ("downloads", {}, "platform inventory"))
        for audience in (0, 1):
            for key, value, message in cases:
                with self.subTest(audience=audience, key=key):
                    versions = [self.hangar_version(), self.hangar_version()]
                    versions[audience][key] = value
                    request.side_effect = [(200, item) for item in versions]
                    with self.assertRaisesRegex(ValueError, message):
                        destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)
                    urlopen.assert_not_called()
            for key, value, message in (("name", "wrong.jar", "filename"), ("sha256Hash", "b" * 64, "SHA-256")):
                versions = [self.hangar_version(), self.hangar_version()]
                versions[audience]["downloads"]["PAPER"]["fileInfo"][key] = value
                request.side_effect = [(200, item) for item in versions]
                with self.assertRaisesRegex(ValueError, message):
                    destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)
                urlopen.assert_not_called()

    @patch.object(destination.urllib.request, "urlopen")
    @patch.object(destination, "request")
    def test_hangar_public_bytes_are_verified_independently_of_metadata(self, request, urlopen):
        request.side_effect = [(200, self.hangar_version()), (200, self.hangar_version())]
        urlopen.return_value.__enter__.return_value = io.BytesIO(b"wrong")
        with self.assertRaisesRegex(ValueError, "JAR bytes conflict"):
            destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)

    @patch.object(destination, "request")
    def test_modrinth_nonpublic_status_never_counts_as_complete(self, request):
        for status in ("draft", "scheduled", "archived", "unlisted", "unknown", None):
            with self.subTest(status=status):
                request.return_value = (200, [self.modrinth_version(status)])
                with self.assertRaisesRegex(ValueError, "not a listed public release"):
                    destination.modrinth(MANIFEST, "sessionpulse", self.directory)

    @patch.object(destination, "request")
    def test_hangar_nonpublic_visibility_never_counts_as_complete(self, request):
        for visibility in ("new", "needsApproval", "softDelete", "hidden", None):
            with self.subTest(visibility=visibility):
                request.return_value = (200, self.hangar_version(visibility))
                with self.assertRaisesRegex(ValueError, "not public"):
                    destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)

    @patch.object(destination, "request")
    def test_anonymous_visibility_and_metadata_must_match(self, request):
        for public in ((404, None), (200, {**self.modrinth_version(), "status": "draft"})):
            request.side_effect = [(200, [self.modrinth_version()]), public]
            with self.assertRaisesRegex(ValueError, "not anonymously accessible"):
                destination.modrinth(MANIFEST, "sessionpulse", self.directory)
        for public in ((404, None), (200, self.hangar_version("needsApproval"))):
            request.side_effect = [(200, self.hangar_version()), public]
            with self.assertRaisesRegex(ValueError, "not anonymously accessible"):
                destination.hangar({**MANIFEST, "hangar_channel": "Beta"}, "SessionPulse", self.directory)


if __name__ == "__main__":
    unittest.main()
