import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from homelab.catalog import SERVICES, DEFAULTS
from homelab.engine import (Settings, DeployError, compose_model, plan, materialize,
                            load_settings, ensure_owned, verify_compose, deploy, action, backup, check_ports)

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.root=self.base/"server"
        self.media=self.base/"media"
    def tearDown(self): self.tmp.cleanup()
    def settings(self, services=DEFAULTS, **kw):
        return Settings(self.root,self.media,tuple(services),**kw).validated()

    def test_plan_is_read_only(self):
        result=plan(self.settings())
        self.assertIn("READ-ONLY",result)
        self.assertFalse(self.root.exists())
        self.assertFalse(self.media.exists())

    def test_all_catalog_ports_unique_except_distinct_protocols_and_ips(self):
        cfg=compose_model(self.settings(SERVICES))
        seen=set()
        for svc in cfg["services"].values():
            for p in svc.get("ports",[]):
                binding=(p["host_ip"],p["published"],p["protocol"])
                self.assertNotIn(binding,seen);seen.add(binding)

    def test_loopback_default_and_no_docker_socket(self):
        cfg=compose_model(self.settings(SERVICES))
        for svc in cfg["services"].values():
            self.assertNotIn("privileged",svc)
            for p in svc.get("ports",[]):self.assertEqual(p["host_ip"],"127.0.0.1")
            for v in svc.get("volumes",[]):self.assertNotIn("docker.sock",v["target"])

    def test_lan_only_plex_dns(self):
        cfg=compose_model(self.settings(SERVICES,lan_ip="192.168.1.55",lan_plex=True,lan_dns=True))
        ext=[(k,p) for k,v in cfg["services"].items() for p in v.get("ports",[]) if p["host_ip"]!="127.0.0.1"]
        self.assertEqual({k for k,_ in ext},{"plex","adguard"})
        self.assertEqual(len(ext),3)
        self.assertEqual(cfg["services"]["plex"]["environment"]["ADVERTISE_IP"],"http://192.168.1.55:32400/")

    def test_invalid_lan_ip(self):
        for ip in ("127.0.0.1","8.8.8.8","0.0.0.0","garbage"):
            with self.assertRaises(DeployError): self.settings(lan_plex=True,lan_ip=ip)

    def test_prowlarr_without_download_clients(self):
        cfg=compose_model(self.settings(["prowlarr"]))
        self.assertEqual(list(cfg["services"]),["prowlarr"])

    def test_qbit_independent(self):
        cfg=compose_model(self.settings(["radarr","qbittorrent"]))
        self.assertNotIn("rdtclient",cfg["services"])
        self.assertEqual(cfg["services"]["qbittorrent"]["volumes"][1]["target"],"/data/downloads")
        self.assertEqual(cfg["services"]["radarr"]["volumes"][1]["target"],"/data")

    def test_plex_read_only_media(self):
        model=compose_model(self.settings(["plex"]))
        self.assertTrue(model["services"]["plex"]["volumes"][-1]["read_only"])

    def test_profiles_for_setup_only(self):
        cfg=compose_model(self.settings(SERVICES))
        for k in ("plextraktsync","isponsorblocktv"):self.assertEqual(cfg["services"][k]["profiles"],[k])
        self.assertNotIn("profiles",cfg["services"]["plex"])

    def test_persist_and_rerun_preserves_dashboard(self):
        s=self.settings()
        materialize(s)
        self.assertEqual(load_settings(self.root),s)
        f=self.root/"homepage"/"settings.yaml"
        f.write_text('{"title":"custom"}')
        materialize(s)
        self.assertEqual(json.loads(f.read_text())["title"],"custom")
        for sub in ("movies","tv","downloads"): self.assertTrue((self.media/sub).is_dir())

    def test_refuse_unmanaged_root(self):
        self.root.mkdir();(self.root/"notes.txt").write_text("existing")
        with self.assertRaises(DeployError):plan(self.settings())
        self.assertEqual((self.root/"notes.txt").read_text(),"existing")

    def test_refuse_selection_change(self):
        materialize(self.settings(["plex"]))
        with self.assertRaises(DeployError):plan(self.settings(["radarr"]))

    def test_refuse_compose_tampering(self):
        s=self.settings()
        materialize(s)
        p=self.root/"compose.json";new=json.loads(p.read_text())
        new["services"]["plex"]["privileged"]=True
        p.write_text(json.dumps(new))
        with self.assertRaises(DeployError):verify_compose(s)

    def test_refuse_media_parent_or_bad_path(self):
        with self.assertRaises(DeployError):Settings(self.root,self.base).validated()
        with self.assertRaises(DeployError):Settings(self.root,self.base/"$media").validated()
        with self.assertRaises(DeployError):Settings(self.root,self.root/"sub").validated()

    def test_dedicated_media_subfolder_allowed(self):
        s=Settings(self.root,self.root/"media").validated();materialize(s)
        self.assertTrue((self.root/"media"/"tv").is_dir())

    def test_reject_unknown_or_duplicate_services(self):
        for v in ((),("plex","plex"),("not-an-image",)):
            with self.assertRaises(DeployError): self.settings(v)

    @patch("homelab.engine.docker_ready")
    @patch("homelab.engine.check_ports")
    @patch("homelab.engine.run",return_value="")
    @patch("homelab.engine.compose")
    def test_deploy_only_base_services(self, compose, run, ports, docker):
        s=self.settings(["plex","isponsorblocktv"])
        deploy(s,lambda _:None)
        calls=[c.args[1] for c in compose.call_args_list]
        self.assertIn(["config","--quiet"],calls)
        self.assertIn(["up","-d","--pull","missing","plex"],calls)
        self.assertTrue((self.root/"homelab.json").exists())

    @patch("homelab.engine.docker_ready")
    @patch("homelab.engine.check_ports",side_effect=DeployError("busy"))
    def test_port_conflict_does_not_materialize(self, ports, docker):
        with self.assertRaises(DeployError):deploy(self.settings(),lambda _:None)
        self.assertFalse(self.root.exists())

    @patch("homelab.engine.docker_ready")
    @patch("homelab.engine.compose")
    def test_remove_never_removes_volumes(self, compose, docker):
        materialize(self.settings())
        action(self.root,"remove",lambda _:None)
        self.assertEqual(compose.call_args.args[1],["down"])
        self.assertTrue(self.media.exists())

    @patch("homelab.engine.docker_ready")
    @patch("homelab.engine.check_ports")
    @patch("homelab.engine.compose")
    def test_start_never_activates_unpaired(self, compose, ports, docker):
        materialize(self.settings(["plex","isponsorblocktv"]))
        compose.side_effect=["","plex"]
        action(self.root,"start",lambda _:None)
        self.assertEqual([c.args[1] for c in compose.call_args_list],[["up","-d","--pull","missing","plex"],["ps","-a","--services"]])

    def test_backup_rejects_media_destination(self):
        materialize(self.settings())
        with self.assertRaises(DeployError):backup(self.root,self.media/"backups",lambda _:None)

if __name__=="__main__":unittest.main()
