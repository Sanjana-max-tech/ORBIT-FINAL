import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings
from app.services import workspace


class WorkspaceServiceTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.previous_root = settings.ORBIT_WORKSPACE_ROOT
        self.previous_limit = settings.ORBIT_WORKSPACE_MAX_FILE_BYTES
        settings.ORBIT_WORKSPACE_ROOT = Path(self.tempdir.name)
        settings.ORBIT_WORKSPACE_MAX_FILE_BYTES = 64

    def tearDown(self):
        settings.ORBIT_WORKSPACE_ROOT = self.previous_root
        settings.ORBIT_WORKSPACE_MAX_FILE_BYTES = self.previous_limit
        self.tempdir.cleanup()

    def test_project_workspaces_are_isolated(self):
        workspace.write_file(1, "src/main.py", "print('one')", overwrite=False)
        workspace.write_file(2, "src/main.py", "print('two')", overwrite=False)
        self.assertEqual(workspace.read_file(1, "src/main.py")["content"], "print('one')")
        self.assertEqual(workspace.read_file(2, "src/main.py")["content"], "print('two')")

    def test_traversal_absolute_and_unsupported_paths_are_rejected(self):
        for value in ("../project_2/a.py", "C:/windows/a.py", "/tmp/a.py", "src/../../a.py"):
            with self.assertRaises(HTTPException):
                workspace.write_file(1, value, "x", overwrite=False)
        with self.assertRaises(HTTPException):
            workspace.write_file(1, "src/program.exe", "x", overwrite=False)

    def test_create_read_update_delete_and_size_limit(self):
        created = workspace.write_file(1, "docs/notes.md", "first", overwrite=False)
        self.assertEqual(created["path"], "docs/notes.md")
        self.assertEqual(workspace.write_file(1, "docs/notes.md", "second", overwrite=True)["size"], 6)
        self.assertEqual(workspace.read_file(1, "docs/notes.md")["content"], "second")
        workspace.delete_file(1, "docs/notes.md")
        with self.assertRaises(HTTPException):
            workspace.read_file(1, "docs/notes.md")
        with self.assertRaises(HTTPException) as error:
            workspace.write_file(1, "src/large.py", "x" * 65, overwrite=False)
        self.assertEqual(error.exception.status_code, 413)

    def test_folder_creation_and_duplicate_file_rejection(self):
        self.assertEqual(workspace.create_folder(1, "src/api")["type"], "folder")
        workspace.write_file(1, "src/api/app.py", "", overwrite=False)
        with self.assertRaises(HTTPException) as error:
            workspace.write_file(1, "src/api/app.py", "", overwrite=False)
        self.assertEqual(error.exception.status_code, 409)
