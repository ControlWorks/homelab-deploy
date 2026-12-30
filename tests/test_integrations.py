import unittest
from homelab.engine import DeployError
from homelab.integrations import root_folder, link_app

class IntegrationTests(unittest.TestCase):
    def test_root_add_and_skip(self):
        rows=[]; calls=[]
        def req(service,key,path,payload=None):
            calls.append((path,payload))
            if payload: rows.append(payload)
            return rows
        self.assertTrue(root_folder("radarr","secret",req))
        self.assertFalse(root_folder("radarr","secret",req))
        self.assertEqual(rows,[{"path":"/data/movies"}])
        self.assertEqual(len(calls),3)
    def test_prowlarr_schema_based_create_and_idempotency(self):
        apps=[]
        schema=[{"implementation":"Sonarr","configContract":"SonarrSettings",
                 "fields":[{"name":k} for k in ("baseUrl","prowlarrUrl","apiKey","syncCategories")]}]
        def req(service,key,path,payload=None):
            self.assertEqual(service,"prowlarr")
            if payload: apps.append(payload); return payload
            return schema if path.endswith("schema") else apps
        self.assertTrue(link_app("sonarr","private","prowlarr-private",req))
        self.assertFalse(link_app("sonarr","private","prowlarr-private",req))
        self.assertEqual(apps[0]["syncLevel"],"addOnly")
        self.assertEqual(apps[0]["fields"][0]["value"],"http://sonarr:8989")
    def test_prowlarr_existing_mismatch_refused(self):
        def req(*args):
            return [{"implementation":"Radarr","name":"Radarr","fields":[{"name":"baseUrl","value":"http://other:7878"}]}]
        with self.assertRaises(DeployError): link_app("radarr","a","b",req)
    def test_schema_drift_refused(self):
        def req(s,k,p,payload=None):
            return [{"implementation":"Radarr","fields":[]}] if p.endswith("schema") else []
        with self.assertRaises(DeployError): link_app("radarr","a","b",req)
