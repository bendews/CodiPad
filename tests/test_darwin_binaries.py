import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import darwin_binaries


class DarwinBinariesTests(unittest.TestCase):
    def test_strip_removes_mach_o_and_updates_manifests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / "extensions/microsoft-authentication/dist"
            dist.mkdir(parents=True)
            (dist / "libmsalruntime.dylib").write_bytes(bytes.fromhex("cffaedfe0c000001") + b"\0" * 24)
            (dist / "msal-node-runtime.node").write_bytes(bytes.fromhex("cafebabe000000020100000c") + b"\0" * 20)
            (dist / "extension.js").write_text("module.exports = {};\n")
            (root / "addon.node").write_bytes(b"\x7fELF" + b"\0" * 28)
            (root / "Example.class").write_bytes(bytes.fromhex("cafebabe00000034") + b"\0" * 8)
            (root / "executable-modes.json").write_text(json.dumps({"schemaVersion": 1, "entries": [
                {"path": "extensions/microsoft-authentication/dist/msal-node-runtime.node", "mode": 0o755},
                {"path": "search", "mode": 0o755},
            ]}))
            (root / "extension-inventory.json").write_text(json.dumps({"schemaVersion": 2}))

            removed = darwin_binaries.strip(root)

            self.assertEqual(removed, [
                "extensions/microsoft-authentication/dist/libmsalruntime.dylib",
                "extensions/microsoft-authentication/dist/msal-node-runtime.node",
            ])
            self.assertTrue((dist / "extension.js").exists())
            self.assertTrue((root / "addon.node").exists())
            self.assertTrue((root / "Example.class").exists())
            modes = json.loads((root / "executable-modes.json").read_text())
            self.assertEqual([row["path"] for row in modes["entries"]], ["search"])
            inventory = json.loads((root / "extension-inventory.json").read_text())
            self.assertEqual(inventory["strippedDarwinBinaries"], removed)
            self.assertEqual(darwin_binaries.find(root), [])
            self.assertEqual(darwin_binaries.main(["darwin_binaries.py", "check", str(root)]), 0)


if __name__ == "__main__":
    unittest.main()
