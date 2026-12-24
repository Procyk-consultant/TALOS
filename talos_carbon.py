# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Local-only CSS presentation host. Existing TALOS callbacks remain authoritative."""
import json
import sys
from pathlib import Path
import webbrowser
from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot, QCoreApplication, QEvent
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QMessageBox, QWidget,
    QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit, QCheckBox, QPushButton)
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile,
    QWebEngineSettings, QWebEngineUrlRequestInterceptor)
from PySide6.QtWebEngineWidgets import QWebEngineView
import backup_gui as original
import talos_presentation as native

ROOT=Path(__file__).resolve().parent
UI=ROOT/"carbon_ui"
INDEX=UI/"index.html"
FONT_ROOT=Path(r"D:\HEPHAESTUS_FORGE_LOCAL_DEV\app\.next\dev\static\media")
FONT_NAMES={"0acc7fdf55eb3220-s.p.532ccaa1.woff2","83afe278b6a6bb3c-s.p.3a6ba036.woff2",
    "051742360c26797e-s.p.102b7f24.woff2","70e3db2de7f94926-s.p.347f98aa.woff2"}
ALLOWED_ASSETS={"talos-source.png","talos-ui.png","ci-ui.png"}

class LocalResources(QWebEngineUrlRequestInterceptor):
    """No network, arbitrary filesystem access, or browser credential integration."""
    def interceptRequest(self, info):
        url=info.requestUrl()
        allowed=False
        if url.scheme()=="qrc":
            allowed=url.path()=="/qtwebchannel/qwebchannel.js"
        elif url.isLocalFile():
            try:
                p=Path(url.toLocalFile()).resolve()
                allowed=(p.is_relative_to(UI) and p.suffix.lower() in {".html",".css",".js",".png"}) or (
                    p.parent==ROOT/"brand_assets" and p.name in ALLOWED_ASSETS) or (
                    p.parent==FONT_ROOT.resolve() and p.name in FONT_NAMES)
            except (OSError, ValueError):
                allowed=False
        info.block(not allowed)

class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self,url,kind,is_main_frame):
        return bool(is_main_frame and url.isLocalFile() and
                    Path(url.toLocalFile()).resolve()==INDEX)
    def createWindow(self,kind):
        return None

class PresentationBridge(QObject):
    changed=Signal(str)
    def __init__(self,window):
        super().__init__()
        self.w=window
        self.ui=window.presentation
        self.last=None
        self.busy=False
        self.authentication=None
    @Slot(result=str)
    def snapshot(self):
        w=self.w
        return json.dumps({
            "modes":[{"label":m,"id":original.MODES[m]} for m in original.VISIBLE_MODES],
            "fileTypes":[{"key":k,"caption":caption} for k,caption,_ in original.FILE_TYPE_OPTIONS],
            "mode":w.mode.get(),"count":w.session_count.get(),"conversation":w.conversation.get(),
            "schedule":w.schedule_time.get(),"files":[k for k,v in w.file_type_vars.items() if v.get()],
            "language":self.ui.language.get(),"theme":self.ui.theme.get(),"translations":native.FR,
            "running":bool(w.worker and w.worker.is_alive()),"paused":not w.pause.is_set(),
            "progressDisplay":self.ui.tr(w.progress.get()),"statusDisplay":self.ui.tr(w.status.get()),
            "maximum":float(w.bar["maximum"]),"value":float(w.bar["value"]),
            "controls":{k:str(v.cget("state"))!="disabled" for k,v in
                (("start",w.go),("pause",w.pause_btn),("resume",w.resume_btn),("stop",w.stop_btn))},
            "log":w.log.get("end-150l","end-1c")[-16000:],
        },ensure_ascii=False)
    def publish(self):
        snapshot=self.snapshot()
        if self.last!=snapshot:
            self.last=snapshot
            self.changed.emit(snapshot)
    def configure(self,payload):
        if not isinstance(payload,dict):return False
        mode=payload.get("mode")
        if mode not in original.VISIBLE_MODES:return False
        for name,limit in (("count",12),("conversation",2048),("schedule",16)):
            if not isinstance(payload.get(name),str) or len(payload[name])>limit:return False
        keys=payload.get("files")
        if not isinstance(keys,list) or not all(isinstance(k,str) and k in self.w.file_type_vars for k in keys):return False
        w=self.w
        w.mode.set(mode);w.session_count.set(payload["count"]);w.conversation.set(payload["conversation"])
        w.schedule_time.set(payload["schedule"])
        for key,value in w.file_type_vars.items():value.set(key in keys)
        w._update_mode()
        return True
    @Slot(str,str)
    def preferences(self,language,theme):
        if language not in ("en","fr") or theme not in native.PALETTES:return
        self.ui.language.set(language);self.ui.theme.set(theme)
        self.ui._apply_language();self.ui._apply_theme();self.ui._persist()
        if self.authentication:self.authentication.refresh_appearance()
        self.publish()
    @Slot(str,str)
    def command(self,action,config):
        w=self.w
        if self.busy:return
        self.busy=True
        try:
            if action in ("configure","start","schedule"):
                if not self.configure(json.loads(config)):return
            # Fixed callbacks only; the web presentation never receives credentials.
            actions={"start":w._start,"pause":w._pause,"resume":w._resume,"stop":w._stop,
                     "schedule":w._schedule,"logs":w._export_logs,"folder":w._open_folder,
                     "authentication":self.open_authentication,"email":lambda:webbrowser.open("mailto:"+native.EMAIL),
                     "linkedin":lambda:webbrowser.open(native.LINKEDIN)}
            if action in actions:
                if action in ("start","pause","resume","stop"):
                    button={"start":w.go,"pause":w.pause_btn,"resume":w.resume_btn,"stop":w.stop_btn}[action]
                    if str(button.cget("state"))=="disabled":return
                actions[action]()
        except (OSError,ValueError,RuntimeError) as exc:
            w.status.set(str(exc))
        finally:
            self.busy=False
            self.publish()
    def open_authentication(self):
        if self.authentication:
            self.authentication.reveal(open_page=True)

class AuthenticationPanel(QFrame):
    # Native input: credentials never pass through WebChannel, DOM or snapshots.
    def __init__(self,window,parent):
        super().__init__(parent)
        self.w=window
        self.ui=window.presentation
        self.setObjectName("authenticationPanel")
        layout=QVBoxLayout(self)
        layout.setContentsMargins(18,12,18,12)
        layout.setSpacing(7)
        head=QHBoxLayout()
        self.heading=QLabel()
        self.heading.setStyleSheet("font-weight:600;font-size:15px")
        head.addWidget(self.heading)
        head.addStretch()
        self.close_button=QPushButton()
        self.close_button.clicked.connect(self.hide)
        head.addWidget(self.close_button)
        layout.addLayout(head)
        self.label=QLabel()
        self.token_input=QLineEdit()
        self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_input.setMaxLength(65536)
        self.label.setBuddy(self.token_input)
        layout.addWidget(self.label)
        layout.addWidget(self.token_input)
        actions=QHBoxLayout()
        self.remember=QCheckBox()
        self.remember.setChecked(self.w.remember.get())
        actions.addWidget(self.remember,1)
        self.open_button=QPushButton()
        self.open_button.clicked.connect(self.open_page)
        actions.addWidget(self.open_button)
        self.apply_button=QPushButton()
        self.apply_button.setObjectName("applyToken")
        self.apply_button.clicked.connect(self.apply)
        self.token_input.returnPressed.connect(self.apply)
        actions.addWidget(self.apply_button)
        layout.addLayout(actions)
        self.message=QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.message_key="Never share your token or save it in a text file."
        self.refresh_appearance()
        self.hide()

    def tr_text(self,en,fr=None):
        return fr if fr and self.ui.language.get()=="fr" else self.ui.tr(en)

    def refresh_appearance(self):
        c=native.PALETTES[self.ui.theme.get()]
        self.setStyleSheet(
            f"QFrame#authenticationPanel{{background:{c['surface']};border-top:1px solid {c['border']};}}"
            f"QLabel,QCheckBox{{color:{c['text']};background:transparent;}}"
            f"QLineEdit,QPushButton{{background:{c['inset']};color:{c['text']};"
            f"border:1px solid {c['border']};border-radius:5px;padding:6px 10px;}}"
            f"QLineEdit:focus,QPushButton:focus{{border:1px solid {c['focus']};}}"
            f"QPushButton#applyToken{{background:{c['gold']};color:{c['gold_text']};font-weight:600;}}")
        self.heading.setText(self.tr_text("Authentication","Authentification"))
        self.close_button.setText(self.tr_text("Close","Fermer"))
        self.label.setText(self.tr_text("ChatGPT access token"))
        self.remember.setText(self.tr_text("Remember token securely on this Windows account"))
        self.open_button.setText(self.tr_text("Open token page"))
        self.apply_button.setText(self.tr_text("Apply token","Appliquer le jeton"))
        self.token_input.setPlaceholderText(self.tr_text("Paste token here","Coller le jeton ici"))
        self.message.setText(self.ui.tr(self.message_key))

    def set_message(self,en,fr=None):
        self.message_key=en
        self.message.setText(self.tr_text(en,fr))

    def reveal(self,open_page=False):
        self.show()
        self.raise_()
        self.token_input.setFocus()
        if open_page:
            self.open_page()

    def open_page(self):
        try:
            if webbrowser.open_new_tab(original.TOKEN_PAGE_URL):
                self.set_message("Never share your token or save it in a text file.")
                return
        except (OSError,ValueError,webbrowser.Error):
            pass
        self.set_message("Could not open browser: "+original.TOKEN_PAGE_URL,
                         "Impossible d'ouvrir le navigateur : "+original.TOKEN_PAGE_URL)

    def apply(self):
        value=self.token_input.text().strip()
        if not value:
            self.set_message("Enter a token first.","Saisissez d'abord un jeton.")
            return
        # Reuse the existing native input and remember preference. The existing
        # start/schedule callbacks retain responsibility for secure storage.
        self.w.token.set(value)
        self.w.remember.set(self.remember.isChecked())
        self.token_input.clear()
        self.set_message("Token entered. Start a backup to verify access.",
                         "Jeton saisi. Demarrez une sauvegarde pour verifier l'acces.")
        self.hide()

    def require_refresh(self,reason):
        self.w.token.set("")
        self.token_input.clear()
        self.reveal()
        self.set_message(reason)

class CarbonWindow(QMainWindow):
    def __init__(self,window):
        super().__init__()
        self.w=window;self.bridge=PresentationBridge(window)
        self.setWindowTitle("TALOS — Cognitive Industries")
        self.setWindowIcon(QIcon(str(ROOT/"brand_assets"/"talos.ico")))
        self.resize(1320,900);self.setMinimumSize(740,580)
        self.profile=QWebEngineProfile(self)
        self.interceptor=LocalResources(self.profile);self.profile.setUrlRequestInterceptor(self.interceptor)
        self.profile.downloadRequested.connect(lambda request:request.cancel())
        self.page=LocalPage(self.profile,self)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,False)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,True)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,False)
        self.view=QWebEngineView(self);self.view.setPage(self.page)
        self.container=QWidget(self);layout=QVBoxLayout(self.container)
        layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        layout.addWidget(self.view,1)
        self.authentication=AuthenticationPanel(window,self.container)
        layout.addWidget(self.authentication)
        self.setCentralWidget(self.container)
        self.bridge.authentication=self.authentication
        window._offer_token_refresh=self.authentication.require_refresh
        self.channel=QWebChannel(self.page);self.channel.registerObject("talos",self.bridge);self.page.setWebChannel(self.channel)
        window.root.withdraw();window.root.protocol("WM_DELETE_WINDOW",window.root.withdraw)
        self._closing=False
        self._ticking=False
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(160)
        self.view.load(QUrl.fromLocalFile(str(INDEX)))
    def tick(self):
        if self._closing or self._ticking or self.bridge.busy:return
        self._ticking=True
        try:
            self.w.root.update()
            self.bridge.publish()
        except original.tk.TclError:
            self.timer.stop()
        finally:
            self._ticking=False

    def closeEvent(self,event):
        if self._closing:
            event.accept();return
        if self.bridge.busy or self._ticking:
            event.ignore();return
        if self.w.worker and self.w.worker.is_alive():
            QMessageBox.information(self,"TALOS",
                self.w.presentation.tr("Please allow the current operation to finish safely."))
            event.ignore();return
        self._closing=True
        self.timer.stop()
        # Disconnect the page before deleting it; the profile must outlive its page.
        self.page.setWebChannel(None)
        self.channel.deregisterObject(self.bridge)
        self.view.stop()
        self.profile.setUrlRequestInterceptor(None)
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        try:
            self.authentication.token_input.clear()
            self.w.token.set("")
            self.w.session_token=None
            self.w.root.destroy()
        except original.tk.TclError:pass
        event.accept()


def main():
    app=QApplication(sys.argv)
    window=CarbonWindow(original.BackupWindow())
    window.show()
    return app.exec()

if __name__=="__main__":
    raise SystemExit(main())
