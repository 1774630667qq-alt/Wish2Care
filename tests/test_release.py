import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.release.promote_formal_design import DESTINATION_DEFAULT, SOURCE_DEFAULT, promote
from wish2care.env import load_local_env


class ReleaseTests(unittest.TestCase):
    def test_promotion_is_read_only_without_human_flag(self):
        before = {
            path.relative_to(DESTINATION_DEFAULT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in DESTINATION_DEFAULT.rglob("*")
            if path.is_file()
        }
        with patch("tools.release.promote_formal_design._validate_formats", return_value=[]):
            result = promote(confirm_human_approval=False)
        after = {
            path.relative_to(DESTINATION_DEFAULT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in DESTINATION_DEFAULT.rglob("*")
            if path.is_file()
        }
        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(after, before)
        self.assertTrue(SOURCE_DEFAULT.is_dir())

    def test_local_env_does_not_override_process_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env").write_text("WISH2CARE_ENABLE_NETWORK_MODE=1\nWISH2CARE_TEST_VALUE=from-file\n", encoding="utf-8")
            (root / ".env.local").write_text("WISH2CARE_TEST_VALUE=from-local\n", encoding="utf-8")
            with patch.dict(os.environ, {"WISH2CARE_TEST_VALUE": "from-process"}, clear=False):
                loaded = load_local_env(root)
                self.assertEqual(os.environ["WISH2CARE_TEST_VALUE"], "from-process")
            self.assertEqual(len(loaded), 2)


if __name__ == "__main__":
    unittest.main()


