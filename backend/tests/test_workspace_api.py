import asyncio
import tempfile
import unittest
from pathlib import Path

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.models import Project


class WorkspaceApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.tempdir = tempfile.TemporaryDirectory()
        self.saved = (settings.ORBIT_WORKSPACE_ROOT, settings.ORBIT_WORKSPACE_MAX_FILE_BYTES,
                      settings.ORBIT_AUTH_REQUIRED, settings.ORBIT_API_KEYS_JSON)
        settings.ORBIT_WORKSPACE_ROOT = Path(self.tempdir.name)
        settings.ORBIT_WORKSPACE_MAX_FILE_BYTES = 64
        settings.ORBIT_AUTH_REQUIRED = False
        settings.ORBIT_API_KEYS_JSON = "{}"

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        db = self.Session()
        db.add_all([Project(id=101, name="One", description="First project workspace"),
                    Project(id=202, name="Two", description="Second project workspace")])
        db.commit()
        db.close()

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        settings.ORBIT_WORKSPACE_ROOT, settings.ORBIT_WORKSPACE_MAX_FILE_BYTES, settings.ORBIT_AUTH_REQUIRED, settings.ORBIT_API_KEYS_JSON = self.saved
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        self.tempdir.cleanup()

    def call(self, method, path, **kwargs):
        async def request():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                return await client.request(method, path, **kwargs)
        return asyncio.run(request())

    def test_file_lifecycle_path_safety_and_project_isolation(self):
        base = "/api/v1/projects/101/workspace"
        created = self.call("POST", f"{base}/file", json={"path": "src/app.py", "content": "print('hello')"})
        self.assertEqual(created.status_code, 201, created.text)
        read = self.call("GET", f"{base}/file", params={"path": "src/app.py"})
        self.assertEqual(read.json()["content"], "print('hello')")
        updated = self.call("PUT", f"{base}/file", params={"path": "src/app.py"}, json={"content": "print('updated')"})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(self.call("GET", "/api/v1/projects/202/workspace/file", params={"path": "src/app.py"}).status_code, 404)
        traversal = self.call("POST", f"{base}/file", json={"path": "../project_202/src/app.py", "content": "x"})
        self.assertEqual(traversal.status_code, 400, traversal.text)
        too_large = self.call("POST", f"{base}/file", json={"path": "src/large.py", "content": "x" * 65})
        self.assertEqual(too_large.status_code, 413, too_large.text)
        self.assertEqual(self.call("DELETE", f"{base}/file", params={"path": "src/app.py"}).status_code, 204)

    def test_workspace_endpoints_enforce_existing_permissions(self):
        settings.ORBIT_AUTH_REQUIRED = True
        settings.ORBIT_API_KEYS_JSON = '{"reader-key":{"actor_id":"reader","projects":{"101":["reader"]}}}'
        endpoint = "/api/v1/projects/101/workspace/files"
        self.assertEqual(self.call("GET", endpoint).status_code, 401)
        self.assertEqual(self.call("GET", endpoint, headers={"x-orbit-api-key": "reader-key"}).status_code, 200)
        denied = self.call("POST", "/api/v1/projects/101/workspace/file", headers={"x-orbit-api-key": "reader-key"},
                           json={"path": "src/blocked.py", "content": ""})
        self.assertEqual(denied.status_code, 403, denied.text)

    def test_project_listing_is_scoped_to_authenticated_grants(self):
        settings.ORBIT_AUTH_REQUIRED = True
        settings.ORBIT_API_KEYS_JSON = (
            '{"project-key":{"actor_id":"one","projects":{"101":["reader"]}},'
            '"wildcard-key":{"actor_id":"all","projects":{"*":["reader"]}}}'
        )

        scoped = self.call("GET", "/api/v1/projects/", headers={"x-orbit-api-key": "project-key"})
        self.assertEqual(scoped.status_code, 200, scoped.text)
        self.assertEqual([project["id"] for project in scoped.json()], [101])

        wildcard = self.call("GET", "/api/v1/projects/", headers={"x-orbit-api-key": "wildcard-key"})
        self.assertEqual(wildcard.status_code, 200, wildcard.text)
        self.assertEqual({project["id"] for project in wildcard.json()}, {101, 202})

        settings.ORBIT_AUTH_REQUIRED = False
        unauthenticated = self.call("GET", "/api/v1/projects/")
        self.assertEqual(unauthenticated.status_code, 200, unauthenticated.text)
        self.assertEqual({project["id"] for project in unauthenticated.json()}, {101, 202})
