# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Offline CARBON desktop acceptance. Run on Windows: python -B test_talos_carbon.py."""
import itertools
import json
from pathlib import Path
import sys
import tempfile
import traceback
from unittest.mock import patch
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import talos_carbon as c

PAGES = ("collection", "files", "schedule", "diagnostics", "settings")

def main():
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        temporary = Path(tmp)
        c.original.VAULT = temporary / "absent"
        c.native.PREFERENCES = temporary / "prefs.json"
        win = c.CarbonWindow(c.original.BackupWindow())
        win.show()
        report = Path("talos-ui-review")
        report.mkdir(exist_ok=True)
        checks = []
        cases = iter(itertools.product(((1320,900),(760,640)), ("en","fr"), ("light","dark"), PAGES))
        failed = []
        commands = []
        # No account access, writes to the operational archive, or scheduler changes.
        win.w._start = lambda: commands.append(("start",win.w.mode.get(),win.w.session_count.get()))
        win.w._schedule = lambda: commands.append(("schedule",win.w.schedule_time.get()))
        win.w._export_logs = lambda: commands.append(("logs",))
        def finish():
            (report/"results.json").write_text(json.dumps({"layout_cases":checks,"callback_calls":commands,"failures":failed},indent=2),encoding="utf-8")
            print("RESULT",len(checks),sum(x["passed"] for x in checks),"failures",failed,"callbacks",commands,flush=True)
            win.close()
            QTimer.singleShot(80,lambda:app.exit(bool(failed)))
        def fail(message):
            failed.append(str(message))
            traceback.print_exc()
            finish()
        def js(code,done=None):
            win.page.runJavaScript(code,0,done or (lambda _:None))
        def step():
            try:
                size,language,theme,page=next(cases)
            except StopIteration:
                interaction()
                return
            win.resize(*size)
            code=("(()=>{const l=document.querySelector('#lang'),t=document.querySelector('#theme');"
                  "l.value="+json.dumps(language)+";l.dispatchEvent(new Event('change'));"
                  "t.value="+json.dumps(theme)+";t.dispatchEvent(new Event('change'));"
                  "document.querySelector('button[data-page="+page+"]').click();"
                  "document.querySelector('#main').scrollTop=0;})()")
            js(code,lambda _:QTimer.singleShot(200,lambda:inspect(size,language,theme,page)))
        def inspect(size,language,theme,page):
            code="""JSON.stringify({
                ready:!!state, modes:document.querySelector('#mode').options.length,
                files:document.querySelectorAll('[data-file]').length,
                lang:document.documentElement.lang, theme:document.body.dataset.theme,
                themeValue:document.querySelector('#theme').value,
                width:innerWidth, doc:document.documentElement.scrollWidth,
                main:document.querySelector('#main').clientWidth,
                scroll:document.querySelector('#main').scrollWidth,
                images:[...document.images].filter(i=>!i.naturalWidth).length,
                toggle:document.querySelector('#sidebar').contains(document.querySelector('#collapse')),
                current:document.querySelector('button[aria-current=page]').dataset.page,
                execution:!!document.querySelector('.execution').offsetWidth,
                logoBackground:getComputedStyle(document.querySelector('.corporate-mark')).backgroundColor,
                panels:[...document.querySelectorAll('.view:not([hidden]) .panel,.execution')].filter(x=>x.offsetWidth).map(x=>[x.clientWidth,x.scrollWidth])
            })"""
            def done(raw):
                try:
                    r=json.loads(raw)
                    passed=(r["ready"] and r["modes"]==6 and r["files"]==19 and
                            r["lang"]==language and r["theme"]==r["themeValue"]==theme and
                            r["current"]==page and r["width"]>=r["doc"]-2 and r["main"]>=r["scroll"]-2 and
                            r["images"]==0 and r["toggle"] and r["execution"]==(page=="collection") and
                            r["logoBackground"]=="rgba(0, 0, 0, 0)" and all(a>=b-2 for a,b in r["panels"]))
                    checks.append({"size":size,"language":language,"theme":theme,"page":page,"passed":bool(passed),**r})
                    if not passed: failed.append([size,language,theme,page,r])
                    if size[0]==1320 or (language=="fr" and theme=="dark"):
                        win.view.grab().save(str(report/f"{size[0]}-{language}-{theme}-{page}.png"))
                    print("CASE",size[0],language,theme,page,bool(passed),flush=True)
                    QTimer.singleShot(15,step)
                except Exception as exc: fail(exc)
            js(code,done)
        def interaction():
            # Authentication must stay in the main window; no browser or real
            # credential access during this offline regression test.
            with patch.object(c.webbrowser,"open_new_tab",return_value=True) as opened:
                win.bridge.command("authentication","")
                opened.assert_called_once_with(c.original.TOKEN_PAGE_URL)
            assert win.authentication.isVisible()
            assert not win.w.root.winfo_viewable()
            assert win.authentication.token_input.echoMode()==c.QLineEdit.EchoMode.Password
            marker="synthetic-test-input"
            win.authentication.token_input.setText(marker)
            win.authentication.remember.setChecked(False)
            win.authentication.apply()
            assert win.w.token.get()==marker and not win.w.remember.get()
            assert not win.authentication.token_input.text()
            assert marker not in win.bridge.snapshot()
            assert not win.authentication.isVisible()
            win.w._offer_token_refresh("Synthetic refresh")
            assert win.authentication.isVisible() and not win.w.token.get()
            assert not win.w.root.winfo_viewable()
            win.authentication.hide()
            print("AUTHENTICATION PASS",flush=True)
            # Exercise visible navigation and callbacks using synthetic operations.
            js("""(()=>{document.querySelector('#collapse').click();
                document.querySelector('button[data-page=collection]').click();
                document.querySelector('#count').value='12';
                document.querySelector('#start').click();
                document.querySelector('button[data-page=schedule]').click();
                document.querySelector('#schedule').value='09:15';
                document.querySelector('[data-action=schedule]').click();
                document.querySelector('button[data-page=diagnostics]').click();
                document.querySelector('[data-action=logs]').click();
                document.querySelector('button[data-page=files]').click();
                document.querySelector('#select-none').click();
                })()""",lambda _:QTimer.singleShot(400,verify_interaction))
        def verify_interaction():
            def done(raw):
                try:
                    r=json.loads(raw)
                    assert r["collapsed"] and r["navigation"]==5 and r["selected"]==0 and r["noOverflow"],r
                    assert commands==[("start","Latest sessions (custom count)","12"),("schedule","09:15"),("logs",)],commands
                    assert not any(v.get() for v in win.w.file_type_vars.values())
                    assert c.native.load_preferences()=={"language":"fr","theme":"dark"}
                    print("INTERACTION PASS",r,flush=True)
                    finish()
                except Exception as exc: fail(exc)
            js("""JSON.stringify({collapsed:document.querySelector('#shell').classList.contains('collapsed'),
                navigation:[...document.querySelectorAll('button[data-page]')].filter(x=>x.offsetWidth).length,
                selected:document.querySelectorAll('[data-file]:checked').length,
                noOverflow:document.querySelector('#main').clientWidth>=document.querySelector('#main').scrollWidth-2})""",done)
        QTimer.singleShot(3000,step)
        QTimer.singleShot(90000,lambda:(failed.append("Timeout"),finish()))
        rc=app.exec()
        print("CLEAN_EXIT",rc,flush=True)
        return rc

if __name__=="__main__":
    sys.exit(main())
