import os
import json
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from knowledge_api import app
from enrichment import search, PublicSearch, chart_png, ChartData

class EnrichmentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{"KAAS_DB":tmp.name+"/test.db","KAAS_ENRICH_PROVIDERS":"iconify,crossref",
            "KAAS_API_KEYS":json.dumps({"admin":{"tenant":"a","role":"admin"},"editor":{"tenant":"a","role":"editor"},
                                      "other":{"tenant":"b","role":"editor"},"consumer":{"tenant":"a","role":"consumer"}})})
        env.start()
        self.addCleanup(env.stop)
        self.c=TestClient(app)
        self.addCleanup(self.c.close)
        self.body={"provider":"iconify","query":"solar energy","public_query_confirmed":True}
    def call(self,method,path,key="editor",**kw):
        return self.c.request(method,path,headers={"X-API-Key":key},**kw)
    def test_private_default_and_tenant_policy(self):
        with patch("knowledge_api.search") as provider:
            self.assertEqual(self.call("POST","/v1/enrich/search",json=self.body).status_code,403)
            provider.assert_not_called()
            self.assertEqual(self.call("POST","/v1/integrations/configure",json={"enabled_providers":["iconify"]}).status_code,403)
            self.assertEqual(self.call("POST","/v1/integrations/configure","admin",json={"enabled_providers":["iconify"]}).status_code,200)
            self.assertEqual(self.call("POST","/v1/enrich/search","other",json=self.body).status_code,403)
            self.assertEqual(self.call("POST","/v1/enrich/search","consumer",json=self.body).status_code,403)
            provider.return_value=[]
            self.assertEqual(self.call("POST","/v1/enrich/search",json=self.body).status_code,200)
            provider.assert_called_once()
    def test_confirmation_and_server_allowlist(self):
        self.assertEqual(self.call("POST","/v1/enrich/search",json={**self.body,"public_query_confirmed":False}).status_code,422)
        self.assertEqual(self.call("POST","/v1/integrations/configure","admin",json={"enabled_providers":["pexels"]}).status_code,422)
    def test_icon_provider_filters_sets(self):
        with patch("enrichment.get_json",return_value={"icons":["lucide:sun","unknown:logo","lucide:bad/name"]}) as mock:
            items=search(PublicSearch(**self.body))
            self.assertEqual([x["icon_id"] for x in items],["lucide:sun"])
            self.assertTrue(items[0]["review_required"])
            self.assertEqual(mock.call_args.args[1]["query"],"solar energy")
    def test_chart(self):
        data=chart_png(ChartData(title="Example",labels=["A","B"],values=[3,6]))
        self.assertTrue(data.startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            chart_png(ChartData(title="Invalid",labels=["A"],values=[1,2]))
    def test_visual_endpoint_isolation(self):
        self.assertEqual(self.call("POST","/v1/packages/nonexistent/enriched-presentation-preview","other",json=self.body).status_code,404)
        self.assertEqual(self.call("POST","/v1/packages/nonexistent/enriched-presentation-preview","consumer",json=self.body).status_code,403)

if __name__=="__main__":
    unittest.main()
