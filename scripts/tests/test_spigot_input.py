import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "spigot-input.py"
SPEC = importlib.util.spec_from_file_location("spigot_input", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class SpigotInputTest(unittest.TestCase):
    def test_source_ref_or_tool_digest_drift_fails_closed(self):
        record = module.load("26.3")
        self.assertEqual(record["revision"], "4663")
        with tempfile.TemporaryDirectory() as temp:
            metadata = Path(temp) / "metadata.json"
            metadata.write_text(json.dumps(record["source_metadata"]))
            module.verify(record, metadata=metadata)
            changed = json.loads(metadata.read_text())
            changed["refs"]["Spigot"] = "0" * 40
            metadata.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "pinned source inputs"):
                module.verify(record, metadata=metadata)
            binary = Path(temp) / "BuildTools.jar"
            binary.write_bytes(b"changed executable")
            with self.assertRaisesRegex(ValueError, "pinned input digest"):
                module.verify(record, buildtools=binary)

    def test_buildtools_comes_from_a_fixed_github_release(self):
        for minecraft in ("1.21.11", "26.1.2", "26.2", "26.3", "26.4", "26.4.1"):
            record = module.load(minecraft)
            self.assertEqual(record["buildtools_build"], "203")
            self.assertEqual(
                record["buildtools_sha256"],
                "6b3bf3238be93f5fbb34312cf3451e749247689aa1936d705c4531b5533e5a5f",
            )
            self.assertEqual(
                module.buildtools_url(record),
                "https://github.com/SpigotMC/BuildTools/releases/download/build/b203/BuildTools.jar",
            )
        for build in ("latest", "lastSuccessfulBuild", "", "0", "b203", "203/../latest"):
            with self.assertRaisesRegex(ValueError, "fixed release number"):
                module.buildtools_url({"buildtools_build": build})

    def test_github_output_names_the_pinned_asset(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "github-output"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--minecraft", "26.3", "--github-output", str(output)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = dict(line.split("=", 1) for line in output.read_text().splitlines())
            self.assertEqual(lines["buildtools_build"], "203")
            self.assertEqual(
                lines["buildtools_url"],
                "https://github.com/SpigotMC/BuildTools/releases/download/build/b203/BuildTools.jar",
            )

    def test_older_protocol_inputs_remain_separate(self):
        old, new = module.load("1.21.11"), module.load("26.3")
        self.assertEqual(old["revision"], "4598")
        self.assertNotEqual(old["source_metadata"]["refs"], new["source_metadata"]["refs"])
        self.assertNotEqual(old["input_sha256"], new["input_sha256"])
        with self.assertRaisesRegex(ValueError, "Unpinned"):
            module.load("26.5")

    def test_each_26_4_input_pins_its_own_revision(self):
        for older, newer, revision in (("26.3", "26.4", "4678"), ("26.4", "26.4.1", "4680")):
            with self.subTest(minecraft=newer):
                previous, record = module.load(older), module.load(newer)
                self.assertEqual(record["minecraft"], newer)
                self.assertEqual(record["revision"], revision)
                self.assertEqual(record["source_metadata"]["name"], record["revision"])
                self.assertEqual(set(record["source_metadata"]["refs"]), {"BuildData", "Bukkit", "CraftBukkit", "Spigot"})
                for name, ref in record["source_metadata"]["refs"].items():
                    self.assertRegex(ref, r"^[0-9a-f]{40}$")
                    self.assertNotEqual(ref, previous["source_metadata"]["refs"][name])
                self.assertNotEqual(record["input_sha256"], previous["input_sha256"])


if __name__ == "__main__":
    unittest.main()
