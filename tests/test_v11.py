import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from homelab.catalog import PRESETS
from homelab.engine import Settings, DeployError, materialize, compose_model, monitor_model, load_settings, MARKER
from homelab.ports import resolve_ports
from homelab.integrations import discover_key, add_download_client
from homelab.network import apply_filters, custom_url, FILTERS
from homelab.preflight import inspect_host,format_preflight
from homelab.health import probe_http

class BetaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/"server"
    def tearDown(self):self.tmp.cleanup()
    def s(self,services,**kw):return Settings(self.root,self.root/"media",tuple(services),**kw).validated()
    def test_presets_validate(self):
        for selection in PRESETS.values():self.s(selection)
    def test_conflicts_remapped(self):
        s=resolve_ports(self.s(["plex","qbittorrent","homepage"]),lambda host,port,proto="tcp":port not in {32400,8080,3000})
        self.assertEqual(len(set(dict(s.ports).values())),3)
        self.assertEqual(set(dict(s.ports).values()),{18000,18001,18002})
        self.assertEqual(s.internal_port("qbittorrent"),s.host_port("qbittorrent"))
        self.assertEqual(s.internal_port("plex"),32400)
        self.assertFalse(self.root.exists())
        cfg=compose_model(s)
        self.assertEqual(cfg["services"]["qbittorrent"]["environment"]["WEBUI_PORT"],str(s.host_port("qbittorrent")))
    def test_fixed_dns_conflict(self):
        with self.assertRaisesRegex(DeployError,"DNS port 53"):
            resolve_ports(self.s(["adguard"]),lambda host,p,proto="tcp":not(p==53 and proto=="udp"))
        self.assertFalse(self.root.exists())
    def test_saved_ports_are_reused(self):
        raw=self.s(["homepage"]);s=resolve_ports(raw,lambda h,p: p!=3000)
        materialize(s)
        self.assertEqual(resolve_ports(raw,lambda *a:False),s)
        self.assertEqual(load_settings(self.root),s)
    def test_interrupted_initialization_resumes(self):
        s=self.s(["homepage","uptime","autokuma"]);materialize(s)
        marker=self.root/MARKER
        marker.write_text(json.dumps({**s.as_dict(),"phase":"initializing"}))
        (self.root/"compose.json").unlink()
        materialize(s)
        self.assertEqual(json.loads(marker.read_text())["phase"],"ready")
    def test_schema1_not_migrated(self):
        s=self.s(["homepage"]);materialize(s)
        (self.root/MARKER).write_text(json.dumps({**s.as_dict(),"schema":1}))
        with self.assertRaisesRegex(DeployError,"another schema"):load_settings(self.root)
    def test_monitors_only_selected_and_no_socket(self):
        s=self.s(["uptime","autokuma","adguard","plex","qbittorrent"])
        cfg=compose_model(s)
        self.assertEqual(set(monitor_model(s)),{"homelab-adguard","homelab-plex","homelab-qbittorrent"})
        self.assertEqual(monitor_model(s)["homelab-adguard"]["port"],53)
        self.assertEqual(monitor_model(s)["homelab-plex"]["url"],"http://plex:32400/identity")
        self.assertNotIn("docker.sock",json.dumps(cfg))
        self.assertEqual(cfg["services"]["autokuma"]["environment"]["AUTOKUMA__ON_DELETE"],"keep")
        self.assertEqual(cfg["services"]["autokuma"]["profiles"],["autokuma"])
        materialize(s)
        self.assertEqual((self.root/"private"/"kuma_password").read_text(),"")
    @patch("homelab.integrations.compose",return_value="<Config><ApiKey>abcSECRET123</ApiKey></Config>")
    def test_discovery_private(self,m):
        logs=[];self.assertEqual(discover_key(self.s(["radarr"]),"radarr",logs.append),"abcSECRET123")
        self.assertTrue(m.call_args.kwargs["secret"])
        self.assertNotIn("abcSECRET123"," ".join(logs))
    @patch("homelab.integrations.compose",return_value="<Config></Config>")
    def test_discovery_missing_key(self,m):
        with self.assertRaises(DeployError):discover_key(self.s(["radarr"]),"radarr",lambda _:None)
    def test_qbit_add_and_idempotent(self):
        rows=[];calls=[]
        schema=[{"implementation":"QBittorrent","fields":[{"name":k} for k in ("host","port","username","password","movieCategory","useSsl")]}]
        def req(app,key,path,payload=None):
            calls.append(path)
            if path.endswith("/schema"):return schema
            if path.endswith("/test"):return None
            if payload:rows.append(payload)
            return rows
        self.assertTrue(add_download_client("radarr","a",18000,"admin","secret",req))
        self.assertIn("/api/v3/downloadclient/test",calls)
        self.assertFalse(add_download_client("radarr","a",18000,"admin","secret",req))
        with self.assertRaises(DeployError):add_download_client("radarr","a",18001,"admin","secret",req)
    def test_filter_add_only_and_idempotent(self):
        old={"url":"https://example.org/old.txt","enabled":False,"rules_count":2}
        rows=[old];logs=[]
        def req(path,payload=None):
            if payload:rows.append({**payload,"enabled":True,"rules_count":13})
            return {"filters":rows}
        for _ in range(2):apply_filters(req,"Balanced","https://example.org/optional.txt",logs.append)
        self.assertEqual(len(rows),4)
        self.assertIs(rows[0],old)
        self.assertFalse(old["enabled"])
    def test_filter_rejects_local_or_credentials(self):
        for url in ["http://example.org/a","https://localhost/a","https://127.0.0.1/a","https://admin:pass@example.org/a","https://x.local/a"]:
            with self.assertRaises(DeployError):custom_url(url)
    def test_readonly_host_scan(self):
        report=format_preflight(inspect_host(self.root))
        self.assertIn("Recommended preset",report)
        self.assertFalse(self.root.exists())

if __name__=="__main__":unittest.main()
