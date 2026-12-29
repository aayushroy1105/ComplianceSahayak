"""Where the local demo may keep its state inside the repository."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/deployment"))
import local_demo  # noqa: E402


class LocalFolderTests(unittest.TestCase):
    def test_only_paths_below_the_ignored_local_folder_are_allowed_in_the_repository(self):
        root = local_demo.ROOT
        for allowed in (root / "local/demo", root / "local/backups/a", root.parent / "elsewhere"):
            self.assertFalse(local_demo.tracked_area(allowed), allowed)
        for refused in (root, root / "local", root / "apps/backend/state", root / "localx"):
            self.assertTrue(local_demo.tracked_area(refused), refused)


if __name__ == "__main__":
    unittest.main()
