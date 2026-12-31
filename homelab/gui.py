"""Windows desktop deployment console. No administrator privileges by default."""
from __future__ import annotations
import sys
from pathlib import Path
from datetime import datetime
import os

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QTimer
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QCheckBox, QLineEdit, QFileDialog, QPlainTextEdit,
    QScrollArea, QFrame, QTabWidget, QMessageBox, QComboBox, QInputDialog
)

from .catalog import SERVICES, DEFAULTS, ADMIN_LINKS, PRESETS
from .cli import default_root
from .engine import Settings, DeployError, plan, deploy, action, backup, load_settings, docker_ready, verify_compose
from .ports import resolve_ports
from .preflight import inspect_host, format_preflight, launch_prerequisite

STYLE = """
QMainWindow,QWidget { background:#f5f6f8; color:#16263a; font-family:'Segoe UI'; font-size:13px; }
QFrame#header { background:#14283d; border-radius:12px; }
QLabel#heading { background:transparent; color:white; font-size:25px; font-weight:700; }
QLabel#subtitle { background:transparent; color:#b7cadc; font-size:12px; }
QLabel#section { color:#14283d; font-size:16px; font-weight:700; }
QLabel#hint { color:#56667a; font-size:12px; }
QFrame#panel { background:white; border:1px solid #dce2e9; border-radius:9px; }
QLineEdit,QComboBox,QPlainTextEdit { background:white; border:1px solid #cbd4df; border-radius:6px; padding:8px; }
QPlainTextEdit { font-family:Consolas; font-size:12px; }
QPushButton { background:white; border:1px solid #becbd8; border-radius:6px; padding:9px 14px; font-weight:600; }
QPushButton:hover { background:#e6eff6; }
QPushButton#primary { background:#166b80; color:white; border:1px solid #166b80; }
QPushButton#primary:hover { background:#10576b; }
QPushButton:disabled { color:#8796a6; background:#e5e9ef; }
QCheckBox { spacing:7px; padding:4px; }
QTabWidget::pane { border:1px solid #dce2e9; border-radius:8px; background:white; }
QTabBar::tab { background:#e6ebf1; padding:10px 22px; margin-right:3px; border-top-left-radius:6px; border-top-right-radius:6px; }
QTabBar::tab:selected { background:white; color:#12687c; font-weight:700; }
"""

class Worker(QThread):
    output = Signal(str)
    outcome = Signal(bool, str)

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def run(self):
        try:
            self.callback(self.output.emit)
            self.outcome.emit(True, "Operation completed. Check output and service readiness.")
        except Exception as exc:
            self.outcome.emit(False, str(exc))
        finally:
            self.callback = None

class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HomeLab Deploy 1.0 release candidate")
        self.resize(1060, 790)
        self.setMinimumSize(870, 700)
        self.worker = None
        self.history = None
        self.checks = {}
        self.buttons = []
        body = QWidget()
        shell = QVBoxLayout(body)
        shell.setContentsMargins(22, 18, 22, 18)
        shell.setSpacing(13)
        head = QFrame(objectName="header")
        hl = QVBoxLayout(head); hl.setContentsMargins(22,16,22,16)
        hl.addWidget(QLabel("HomeLab Deploy", objectName="heading"))
        hl.addWidget(QLabel("Windows 11  •  Reproducible infrastructure  •  Version 1.0 RC", objectName="subtitle"))
        shell.addWidget(head)
        self.tabs = QTabWidget()
        shell.addWidget(self.tabs, 1)
        self.build_check()
        self.build_deploy()
        self.build_onboarding()
        self.build_manage()
        self.status = QLabel("Ready — preview makes no changes.", objectName="hint")
        shell.addWidget(self.status)
        self.setCentralWidget(body)

    def label(self, text, layout):
        layout.addWidget(QLabel(text, objectName="section"))

    def hint(self, text, layout):
        lab = QLabel(text, objectName="hint"); lab.setWordWrap(True); layout.addWidget(lab)

    def button(self, title, callback, layout, primary=False):
        btn = QPushButton(title)
        if primary: btn.setObjectName("primary")
        btn.clicked.connect(callback)
        layout.addWidget(btn)
        self.buttons.append(btn)
        return btn

    def browse(self, edit):
        chosen = QFileDialog.getExistingDirectory(self, "Select directory", edit.text())
        if chosen: edit.setText(chosen)

    def path_field(self, layout, label, initial):
        layout.addWidget(QLabel(label))
        row=QHBoxLayout()
        field=QLineEdit(str(initial)); row.addWidget(field,1)
        self.button("Browse…", lambda: self.browse(field), row)
        layout.addLayout(row)
        return field

    def build_check(self):
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(17,14,17,14)
        self.label("Check your laptop first",layout)
        self.hint("Scan hardware and local Docker readiness. New deployment only. WSL 2 and Docker Desktop require owner approval and may require a restart.",layout)
        row=QHBoxLayout()
        self.button("Scan PC",self.scan_pc,row,True)
        self.button("Install WSL 2…",lambda:self.prerequisite("wsl"),row)
        self.button("Install Docker Desktop…",lambda:self.prerequisite("docker"),row)
        layout.addLayout(row)
        self.pc_output=QPlainTextEdit();self.pc_output.setReadOnly(True)
        layout.addWidget(self.pc_output,1)
        self.button("Continue to service selection",lambda:self.tabs.setCurrentIndex(1),layout,True)
        self.tabs.addTab(page,"1  Check PC")

    def scan_pc(self):
        root=Path(self.root.text())
        self.launch(lambda log: log(format_preflight(inspect_host(root))),target=self.pc_output)

    def prerequisite(self,kind):
        if self.confirm("Install "+kind,"Open the official Windows installation command in a visible terminal? Review prompts and licenses. Restart manually if required."):
            try:launch_prerequisite(kind)
            except Exception as e:self.error(str(e))

    def build_deploy(self):
        page=QWidget(); outer=QHBoxLayout(page); outer.setContentsMargins(17,14,17,14)
        left=QVBoxLayout(); left.setSpacing(9); right=QVBoxLayout()
        outer.addLayout(left, 5); outer.addLayout(right, 5)
        self.label("Deployment settings", left)
        self.root = self.path_field(left,"Deployment folder",default_root())
        self.media = self.path_field(left,"Media folder",default_root() / "media")
        self.root.editingFinished.connect(self.refresh_media)
        self.button("Open existing deployment", self.open_existing, left)
        left.addWidget(QLabel("Timezone (IANA)"))
        self.tz = QLineEdit("America/New_York"); left.addWidget(self.tz)
        self.lan_plex = QCheckBox("Allow Plex on this laptop's LAN IPv4")
        self.lan_dns = QCheckBox("Allow AdGuard DNS on LAN IPv4 (opt-in)")
        left.addWidget(self.lan_plex); left.addWidget(self.lan_dns)
        self.ip = QLineEdit(); self.ip.setPlaceholderText("Private IPv4, e.g. 192.168.1.50"); left.addWidget(self.ip)
        self.hint("Administrative web interfaces stay on localhost. Router DNS and firewall are never changed.", left)
        self.label("Choose services", right)
        row=QHBoxLayout();self.preset=QComboBox();self.preset.addItems(PRESETS);self.preset.setCurrentText("Media server")
        row.addWidget(self.preset,1);self.button("Apply preset",self.apply_preset,row);right.addLayout(row)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        content=QWidget(); grid=QVBoxLayout(content); grid.setContentsMargins(4,0,4,0); grid.setSpacing(2)
        for key, app in SERVICES.items():
            check=QCheckBox(app.title)
            check.setToolTip(app.description)
            check.setChecked(key in DEFAULTS)
            self.checks[key]=check
            grid.addWidget(check)
        grid.addStretch()
        scroll.setWidget(content); right.addWidget(scroll,1)
        self.hint("AutoKuma, PlexTraktSync and iSponsorBlockTV are staged until authorized. Tailscale is installed separately as a Windows client.", right)
        self.hint("Optional download clients are independent; Prowlarr can search without either.", right)
        row=QHBoxLayout(); self.button("Preview plan", self.preview, row); self.button("Deploy", self.install, row, True); left.addLayout(row)
        left.addStretch()
        self.tabs.addTab(page,"2  Select & deploy")

    def apply_preset(self):
        for key,check in self.checks.items():check.setChecked(key in PRESETS[self.preset.currentText()])
        if not self.checks["plex"].isChecked():self.lan_plex.setChecked(False)
        if not self.checks["adguard"].isChecked():self.lan_dns.setChecked(False)

    def refresh_media(self):
        if self.media.text() == str(default_root() / "media"):
            self.media.setText(str(Path(self.root.text()) / "media"))

    def build_manage(self):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(17,14,17,14)
        self.label("Project operations", layout)
        self.hint("Commands target only the project in the deployment folder. Removing containers preserves media and app state.", layout)
        row=QHBoxLayout()
        for label, verb in [("Status","status"),("Start","start"),("Stop","stop"),("Update","update"),("Remove containers","remove")]:
            self.button(label, lambda checked=False,v=verb:self.manage(v), row)
        layout.addLayout(row)
        row=QHBoxLayout(); self.button("Back up configuration…", self.do_backup, row)
        self.button("Save displayed output…", self.save_output, row); layout.addLayout(row)
        self.output=QPlainTextEdit(); self.output.setReadOnly(True)
        self.output.setPlaceholderText("Preview your plan or run an operation to see details.")
        layout.addWidget(self.output,1)
        self.tabs.addTab(page,"4  Operations & logs")

    def build_onboarding(self):
        scroll=QScrollArea();scroll.setWidgetResizable(True)
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(17,14,17,14)
        self.label("Open deployed services",layout)
        self.hint("Create your own admin accounts and complete each app's first-run wizard. Links use your saved local ports.",layout)
        grid=QGridLayout()
        for i,key in enumerate(k for k in ADMIN_LINKS if k!="adguard_admin"):
            btn=QPushButton(SERVICES[key].title)
            btn.clicked.connect(lambda checked=False,k=key:self.open_app(k))
            grid.addWidget(btn,i//3,i%3);self.buttons.append(btn)
        layout.addLayout(grid)
        row=QHBoxLayout();self.button("AdGuard admin (after wizard)",lambda:self.open_app("adguard_admin"),row);self.button("Verify service reachability",self.verify_apps,row,True);layout.addLayout(row)
        self.label("Connect media services",layout)
        self.button("Auto-connect Prowlarr + Arr (discover local keys)",self.connect_arr,layout,True)
        self.button("Manual Arr keys (fallback)",lambda:self.connect_arr(manual=True),layout)
        self.button("Connect qBittorrent to Arr…",self.connect_qbit,layout)
        self.hint("Choose authorized indexers in Prowlarr. In qBittorrent, create credentials and set /data/downloads as the save path. Plex, Pulsarr and SuggestArr still require your account, root folders and quality/profile choices.",layout)
        self.label("Networking and monitoring",layout)
        self.button("Create automatic Kuma monitors…",self.setup_monitors,layout,True)
        self.button("Apply AdGuard filter profile…",self.adguard,layout)
        self.button("Install Tailscale…",lambda:self.prerequisite("tailscale"),layout)
        self.hint("Create Kuma's admin account and finish the AdGuard wizard first. Router DNS is not changed. Use your exact optional YouTube filter URL; filtering may break playback.",layout)
        self.hint("Maintainerr: create your own connections, review rules and simulate before enabling any deletion. Beszel: pair the native Windows agent and add your media drive to EXTRA_FILESYSTEMS. Speedtest Tracker: change initial credentials and configure alerts on your own thresholds. See docs/FIRST-RUN.md.",layout)
        self.button("Beszel Windows agent guide",lambda:QDesktopServices.openUrl(QUrl("https://beszel.dev/guide/agent-installation")),layout)
        self.label("Optional account and TV pairing",layout)
        row=QHBoxLayout();self.staged=QComboBox();self.staged.addItems(["plextraktsync","isponsorblocktv"])
        row.addWidget(self.staged);self.button("Activate after setup",self.activate,row);layout.addLayout(row)
        self.button("Show pairing commands",self.pairing,layout)
        self.hint("iSponsorBlockTV pairs with supported TV devices. It is not a universal mobile or YouTube ad blocker.",layout)
        layout.addStretch();scroll.setWidget(page);self.tabs.addTab(scroll,"3  Connect & monitor")

    def open_app(self,key):
        try:
            s=load_settings(Path(self.root.text()))
            actual="adguard" if key=="adguard_admin" else key
            if actual not in s.services:raise DeployError("This app was not selected in the deployment.")
            QDesktopServices.openUrl(QUrl(s.local_url(key)))
        except Exception as e:self.error(str(e))

    def verify_apps(self):
        from .health import verify
        root=Path(self.root.text());self.launch(lambda log:verify(root,log))

    def credentials(self,title):
        u,ok=QInputDialog.getText(self,title,"Local app username")
        if not ok or not u:return None
        p,ok=QInputDialog.getText(self,title,"Local app password",QLineEdit.EchoMode.Password)
        return (u,p) if ok and p else None

    def connect_qbit(self):
        from .integrations import connect_qbit
        if not self.confirm("qBittorrent","Have you set a private admin password and /data/downloads as the save path? Add missing clients to all running managed Arr apps and test their connections?"):return
        creds=self.credentials("qBittorrent")
        if creds:
            root=Path(self.root.text());self.launch(lambda log:connect_qbit(root,*creds,log))

    def setup_monitors(self):
        from .network import configure_kuma
        if not self.confirm("Automatic monitors","Finish Kuma's account setup first. AutoKuma will manage generated monitors only. Store its local login in restricted project files?"):return
        creds=self.credentials("Uptime Kuma")
        if creds:
            root=Path(self.root.text());self.launch(lambda log:configure_kuma(root,*creds,log))

    def adguard(self):
        from .network import FILTERS,configure_adguard
        profile,ok=QInputDialog.getItem(self,"AdGuard profile","Select add-only filter profile",list(FILTERS),0,False)
        if not ok:return
        extra,ok=QInputDialog.getText(self,"Optional custom blocklist","Public HTTPS URL for your optional exact YouTube list (blank skips it)")
        if not ok:return
        if not self.confirm("Apply filters","Only use reputable lists you trust. Filtering can break websites and video playback. Existing filters stay unchanged. Proceed?"):return
        creds=self.credentials("AdGuard Home")
        if creds:
            root=Path(self.root.text());self.launch(lambda log:configure_adguard(root,*creds,profile,extra,log))

    def pairing(self):
        try:
            s=load_settings(Path(self.root.text()))
            if self.staged.currentText() not in s.services:raise DeployError("Select and deploy this service first.")
            verify_compose(s)
            cmds=("docker compose -f compose.json run --rm plextraktsync login\n"
                  "docker compose -f compose.json run --rm plextraktsync trakt-login" if self.staged.currentText()=="plextraktsync"
                  else "docker compose -f compose.json run --rm isponsorblocktv --setup-cli")
            QMessageBox.information(self,"Pair in PowerShell",f"Open PowerShell in {s.root} and run:\n\n{cmds}\n\nFollow upstream prompts. Activate after successful authorization.")
        except Exception as e:self.error(str(e))

    def settings(self):
        return Settings(Path(self.root.text()), Path(self.media.text()),
                        tuple(k for k,v in self.checks.items() if v.isChecked()),self.tz.text().strip(),
                        self.ip.text().strip(),self.lan_plex.isChecked(),self.lan_dns.isChecked()).validated()

    def open_existing(self):
        try:
            s=load_settings(Path(self.root.text()))
            self.root.setText(str(s.root)); self.media.setText(str(s.media));self.tz.setText(s.tz);self.ip.setText(s.lan_ip)
            self.lan_dns.setChecked(s.lan_dns);self.lan_plex.setChecked(s.lan_plex)
            for k,check in self.checks.items():check.setChecked(k in s.services)
            self.status.setText("Loaded existing deployment settings.")
        except Exception as e: self.error(str(e))

    def error(self,msg):
        QMessageBox.warning(self,"HomeLab Deploy",msg)

    def preview(self):
        try:
            self.preview_settings=resolve_ports(self.settings())
            self.output.setPlainText(plan(self.preview_settings))
            self.tabs.setCurrentIndex(3)
            self.status.setText("Plan ready. No files created or services changed.")
        except Exception as e: self.error(str(e))

    def confirm(self,title,detail):
        return QMessageBox.question(self,title,detail,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

    def install(self):
        try:
            s=resolve_ports(self.settings())
            summary=plan(s)
        except Exception as e:
            self.error(str(e));return
        dialog=QMessageBox(self);dialog.setWindowTitle("Review deployment")
        dialog.setText(f"Deploy {len(s.services)} services into {s.root}?")
        dialog.setInformativeText("Expand details to review the exact port mappings. Docker Desktop must be running; existing services will not be stopped.")
        dialog.setDetailedText(summary)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        if dialog.exec()==QMessageBox.StandardButton.Yes:
            self.output.setPlainText(summary)
            self.launch(lambda log:deploy(s,log))

    def manage(self,verb):
        root=Path(self.root.text())
        if verb in {"stop","remove","update"} and not self.confirm("Confirm "+verb,"Apply this operation to the managed project only? Back up before updating."):
            return
        self.launch(lambda log:action(root,verb,log))

    def activate(self):
        root=Path(self.root.text()); key=self.staged.currentText()
        if self.confirm("Activate staged service",f"Have you finished {key} authorization or device pairing?"):
            self.launch(lambda log:action(root,"activate",log,key))

    def connect_arr(self,checked=False,manual=False):
        from .integrations import connect
        try:
            s=load_settings(Path(self.root.text()))
        except Exception as e:
            self.error(str(e));return
        apps=[k for k in ("radarr","sonarr") if k in s.services]
        if "prowlarr" not in s.services or not apps:
            self.error("Deploy Prowlarr and at least one of Radarr/Sonarr first.");return
        if not self.confirm("Connect local apps","Add missing library root folders and Prowlarr connections using the selected deployment. Existing connections will not be replaced. API keys remain in memory only in this installer."):return
        if not manual:
            self.launch(lambda log:connect(s.root,None,{app:None for app in apps},log));return
        pk,ok=QInputDialog.getText(self,"Prowlarr","API key (Settings → General)",QLineEdit.EchoMode.Password)
        if not ok or not pk:return
        keys={}
        for name in apps:
            key,ok=QInputDialog.getText(self,name.capitalize(),"API key (Settings → General)",QLineEdit.EchoMode.Password)
            if not ok or not key:return
            keys[name]=key
        self.launch(lambda log:connect(s.root,pk,keys,log))

    def do_backup(self):
        dest=QFileDialog.getExistingDirectory(self,"Choose separate backup destination")
        if not dest: return
        if self.confirm("Back up configuration","This temporarily stops managed services, copies their app state, and restarts services that were running. Archives contain credentials and must remain private. Media is not included."):
            root=Path(self.root.text()); self.launch(lambda log:backup(root,Path(dest),log))

    def launch(self,callback,target=None):
        if self.worker and self.worker.isRunning():return
        if target is None:self.tabs.setCurrentIndex(3)
        target=target or self.output
        self.current_output=target
        target.appendPlainText("\n"+datetime.now().isoformat(timespec="seconds")+" • Operation started")
        for btn in self.buttons:btn.setEnabled(False)
        self.status.setText("Working… Docker output appears when each command exits.")
        self.worker=Worker(callback)
        self.worker.output.connect(target.appendPlainText)
        self.worker.outcome.connect(self.finished)
        self.worker.start()

    def finished(self,ok,msg):
        for btn in self.buttons:btn.setEnabled(True)
        self.current_output.appendPlainText(("DONE: " if ok else "ERROR: ")+msg)
        self.status.setText(msg)
        if not ok: self.error(msg)

    def save_output(self):
        out,_=QFileDialog.getSaveFileName(self,"Save private operation log","homelab-log.txt","Text (*.txt)")
        if out:
            try:Path(out).write_text(self.output.toPlainText(),encoding="utf-8")
            except OSError as e:self.error(str(e))

    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():
            self.error("Wait for the current operation to finish before closing.");event.ignore()
        else:event.accept()

def main():
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win=Main();win.show()
    if "--smoke" in sys.argv:
        assert win.tabs.count()==4 and len(win.checks)==len(SERVICES)
        QTimer.singleShot(150,app.quit)
    return app.exec()

if __name__=="__main__":
    sys.exit(main())
