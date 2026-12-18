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
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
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
                     "native":self.show_native,"email":lambda:webbrowser.open("mailto:"+native.EMAIL),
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
    def show_native(self):
        self.w.root.deiconify();self.w.root.lift()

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
        self.view=QWebEngineView(self);self.view.setPage(self.page);self.setCentralWidget(self.view)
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
