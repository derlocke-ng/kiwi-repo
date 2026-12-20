"""Offline publication policy checks. No signing key, network or Flatpak installs."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import publish as p


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.info = {"app": p.APP, "fingerprint": p.KEY, "version": "1.0.1", "sha256": "a" * 64}
        self.release = {"tagName": "v1.0.2", "isDraft": False, "isPrerelease": False, "assets": [
            {"name": "appshelf-1.0.2-x86_64.flatpak" + suffix, "digest": "sha256:" + "a" * 64,
             "state": "uploaded"} for suffix in ("", ".sha256")]}

    def test_numeric_version_order_and_no_op(self):
        self.assertTrue(p.newer(dict(self.info, version="1.0.9"), "1.0.10", "b" * 64))
        self.assertFalse(p.newer(self.info, "1.0.1", "a" * 64))
        for ver in ("1.0.0", "1.0.1", "1.2.0-rc.1", "nightly"):
            with self.subTest(ver=ver), self.assertRaises(SystemExit):
                p.newer(self.info, ver, "b" * 64)

    def test_rejects_changed_channel_or_key(self):
        for field in ("app", "fingerprint"):
            with self.subTest(field=field), self.assertRaises(SystemExit):
                p.newer(dict(self.info, **{field: "other"}), "1.0.2", "b" * 64)

    def test_only_stable_completed_releases(self):
        with patch.object(p, "run", return_value=json.dumps(self.release)):
            self.assertEqual(p.release_info()[0], "1.0.2")
        for change in ({"isDraft": True}, {"isPrerelease": True}, {"tagName": "v1.0.2-rc"}, {"assets": []}):
            with patch.object(p, "run", return_value=json.dumps(dict(self.release, **change))), self.assertRaises(SystemExit):
                p.release_info()

    def test_bad_checksum_or_download(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = b"example"
            digest = hashlib.sha256(data).hexdigest()
            (root / "app").write_bytes(data)
            (root / "app.sha256").write_text(digest + "  app\n")
            checks = {"app": digest, "app.sha256": p.sha256(root / "app.sha256")}
            p.check_assets(root, "app", checks)
            (root / "app.sha256").write_text(digest + "  other\n")
            checks["app.sha256"] = p.sha256(root / "app.sha256")
            with self.assertRaises(SystemExit):
                p.check_assets(root, "app", checks)
            (root / "app").write_bytes(b"partial")
            with self.assertRaises(SystemExit):
                p.check_assets(root, "app", checks)

    def test_wrong_ref_or_permissions_stops_before_signing(self):
        with patch.object(p, "run", return_value="app/other/x86_64/stable"), self.assertRaises(SystemExit):
            p.check_bundle("unused", "1.0.2")
        with patch.object(p, "run", side_effect=[p.REF, "[System Bus Policy]\nexample=talk"]), self.assertRaises(SystemExit):
            p.check_bundle("unused", "1.0.2")


if __name__ == "__main__":
    unittest.main()
