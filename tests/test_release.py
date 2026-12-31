import base64
import json
import tempfile
import unittest
from pathlib import Path
from homelab.catalog import PRESETS
from homelab.engine import Settings, compose_model, dashboard_model, monitor_model, materialize, verify_compose, DeployError
from homelab.ports import resolve_ports

class ReleaseMonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"deploy"
    def settings(self, keys):
        return resolve_ports(Settings(self.root,self.root/"media",tuple(keys)),lambda *args:True)
    def test_new_services_in_full_preset(self):
        self.assertTrue({"maintainerr","beszel","speedtest"} <= set(PRESETS["Complete home lab"]))
    def test_ports_data_and_dashboard(self):
        s=self.settings(["maintainerr","beszel","speedtest","homepage","uptime","autokuma"])
        m=compose_model(s)
        for k,p in {"maintainerr":6246,"beszel":8090,"speedtest":80}.items():
            self.assertEqual(m["services"][k]["ports"][0]["target"],p)
            self.assertEqual(m["services"][k]["ports"][0]["host_ip"],"127.0.0.1")
            self.assertEqual(monitor_model(s)["homelab-"+k]["port"],p)
            self.assertIn(s.local_url(k),json.dumps(dashboard_model(s)))
        self.assertNotIn("docker.sock",json.dumps(m))
        self.assertEqual(m["services"]["speedtest"]["environment"]["APP_URL"],s.local_url("speedtest"))
        self.assertEqual(m["services"]["speedtest"]["environment"]["DB_CONNECTION"],"sqlite")
        self.assertNotIn("APP_KEY",json.dumps(m))
    def test_key_generated_once_and_private(self):
        s=self.settings(["speedtest"])
        materialize(s)
        key=s.root/"private"/"speedtest.env"
        original=key.read_text().strip()
        self.assertEqual(len(base64.b64decode(original.removeprefix("APP_KEY=base64:"),validate=True)),32)
        materialize(s)
        self.assertEqual(key.read_text().strip(),original)
        self.assertNotIn(original,(s.root/"compose.json").read_text())
        key.unlink()
        with self.assertRaisesRegex(DeployError,"encryption key"):verify_compose(s)
        with self.assertRaises(DeployError):materialize(s)
        self.assertFalse(key.exists())
    def test_distinct_deployment_keys(self):
        a=self.settings(["speedtest"]);materialize(a)
        self.root=Path(self.temp.name)/"other"
        b=self.settings(["speedtest"]);materialize(b)
        self.assertNotEqual((a.root/"private"/"speedtest.env").read_bytes(),(b.root/"private"/"speedtest.env").read_bytes())
    def test_no_credentials_or_delete_rules_for_maintainerr(self):
        s=self.settings(["maintainerr"]);model=compose_model(s)["services"]["maintainerr"]
        self.assertEqual(model["environment"],{"TZ":s.tz})
        self.assertEqual(len(model["volumes"]),1)

if __name__ == "__main__":unittest.main()
