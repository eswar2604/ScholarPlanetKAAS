import json
import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from knowledge_api import app

class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"KAAS_DB": tmp.name + "/test.db", "KAAS_API_KEYS": json.dumps({
            "edit": {"tenant":"a","role":"editor"},
            "review": {"tenant":"a","role":"reviewer"},
            "consume": {"tenant":"a","role":"consumer"},
            "other": {"tenant":"b","role":"editor"},
        })})
        env.start()
        self.addCleanup(env.stop)
        self.c = TestClient(app)
        self.addCleanup(self.c.close)

    def call(self, method, path, key="edit", **kw):
        return self.c.request(method, path, headers={"X-API-Key":key}, **kw)

    def setup_package(self):
        r = self.call("POST","/v1/sources",json={"title":"Manual","text":"Employees must complete safety orientation.\nReport incidents to management."})
        self.assertEqual(r.status_code,201)
        sid = r.json()["id"]
        r = self.call("POST","/v1/packages",json={"recipe":"employee_onboarding","audience":"employees","objective":"safety orientation","source_ids":[sid]})
        self.assertEqual(r.status_code,201)
        return sid,r.json()

    def test_lifecycle_and_invalidation(self):
        sid,p = self.setup_package()
        pid = p["id"]
        self.assertEqual(p["content"]["evidence"][0]["text"],"Employees must complete safety orientation.")
        self.assertEqual(self.call("GET",f"/v1/published/{pid}","consume").status_code,404)
        self.assertEqual(self.call("POST",f"/v1/packages/{pid}/approve",json={"note":"Checked"}).status_code,403)
        self.assertEqual(self.call("POST",f"/v1/packages/{pid}/approve","review",json={"note":"Checked"}).status_code,200)
        self.assertEqual(self.call("POST",f"/v1/packages/{pid}/publish","review").status_code,200)
        self.assertEqual(self.call("GET",f"/v1/published/{pid}","consume").status_code,200)
        r = self.call("POST",f"/v1/sources/{sid}/versions",json={"text":"New safety procedure."})
        self.assertEqual(r.json()["version"],2)
        self.assertEqual(r.json()["impacted_packages"][0]["package_id"],pid)
        self.assertEqual(self.call("GET",f"/v1/published/{pid}","consume").status_code,409)
        self.assertEqual(self.call("POST",f"/v1/sources/{sid}/versions",json={"text":"New safety procedure."}).json()["version"],2)

    def test_isolation(self):
        sid,p = self.setup_package()
        pid = p["id"]
        self.assertEqual(self.call("GET",f"/v1/packages/{pid}","other").status_code,404)
        self.assertEqual(self.call("POST",f"/v1/sources/{sid}/versions","other",json={"text":"Attack"}).status_code,404)
        self.assertEqual(self.call("POST","/v1/packages","other",json={"recipe":"employee_onboarding","audience":"staff","objective":"test","source_ids":[sid]}).status_code,404)
        self.assertEqual(self.call("GET","/v1/impact","other").json(),{"dependencies":[]})
        self.assertEqual(self.call("GET","/v1/recipes","bad").status_code,401)
        self.assertEqual(self.call("GET","/v1/sources","other").json(),[])
        self.assertEqual(self.call("GET","/v1/packages","other").json(),[])
        self.assertEqual(self.call("GET","/v1/packages","consume").status_code,403)

    def test_stale_draft(self):
        sid,p = self.setup_package()
        self.call("POST",f"/v1/sources/{sid}/versions",json={"text":"Changed text"})
        self.assertEqual(self.call("POST",f"/v1/packages/{p['id']}/approve","review",json={"note":"Checked"}).status_code,409)

if __name__ == "__main__":
    unittest.main()
