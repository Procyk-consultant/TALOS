# Copyright (c) 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file is strictly prohibited.
"""Beginner-friendly Windows control window for the current ChatGPT backup method."""
import base64
import datetime
import getpass
import json
import os
import queue
import re
import subprocess
import sys
import time
import threading
import traceback
import webbrowser
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from backup_runtime import (BackupRuntime, BackupStopped, AuthenticationExpired,
                            parse_session_limit, legacy)
from file_selection import FILE_TYPE_OPTIONS

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "chatgpt_full_archive"
VAULT = ROOT / "backup_token.dpapi"
TOKEN_PAGE_URL = "https://chatgpt.com/api/auth/session"
TASK_NAME = "ChatGPT Local Backup Daily"
MODES = {"Full library backup": "full",
         "Latest sessions (custom count)": "latest250",
         "Latest 250 sessions": "latest250",
         "One conversation": "single",
         "Repair local incomplete transcripts": "repair",
         "Verify existing archive": "verify",
         "Projects, GPTs, plugins and skills reference inventory": "inventory"}
VISIBLE_MODES = tuple(name for name in MODES if name != "Latest 250 sessions")


def secure_token(action, token=""):
    """DPAPI protection tied to the signed-in Windows account; no plaintext disk secrets."""
    if os.name != "nt":
        raise RuntimeError("Secure token storage requires Windows.")
    if action == "encrypt":
        ps = "$s=[Console]::In.ReadToEnd().Trim(); if(-not $s){exit 2}; $v=ConvertTo-SecureString -String $s -AsPlainText -Force; [Console]::Out.Write((ConvertFrom-SecureString $v))"
        data = token
    elif action == "decrypt":
        if not VAULT.exists():
            return ""
        ps = "$raw=[Console]::In.ReadToEnd(); $s=ConvertTo-SecureString $raw; $b=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); try{[Console]::Out.Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($b))}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b)}"
        data = VAULT.read_text(encoding="utf-8")
    else:
        raise ValueError("Unsupported secret action.")
    output = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-Command", ps], input=data, text=True, capture_output=True, timeout=20)
    if output.returncode:
        raise RuntimeError("Windows could not access the encrypted session token.")
    if action == "encrypt":
        temp = VAULT.with_suffix(".dpapi.part")
        temp.write_text(output.stdout.strip(), encoding="utf-8")
        os.replace(temp, VAULT)
        return ""
    return output.stdout.strip()


def token_for_run(input_token=""):
    if input_token.strip():
        return legacy.clean_input_token(input_token.strip())
    try:
        return legacy.clean_input_token(secure_token("decrypt"))
    except Exception:
        return ""


def seconds_until_token_expiry(token):
    """JWT expiration is advisory until server authentication verifies it."""
    try:
        chunk = token.split(".")[1]
        padded = chunk + ("=" * (-len(chunk) % 4))
        claims = json.loads(base64.urlsafe_b64decode(padded))
        expiry = claims.get("exp")
        return (float(expiry) - time.time()) if isinstance(expiry, (float, int)) else None
    except (IndexError, UnicodeError, ValueError, TypeError):
        return None


def parse_conversation_id(text):
    match = re.search(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})", text or "")
    return match.group(1) if match else ""


def schedule_daily(hhmm):
    if os.name != "nt":
        raise RuntimeError("Task scheduling requires Windows.")
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", hhmm):
        raise ValueError("Time must be formatted HH:MM, e.g. 08:00.")
    launcher = ROOT / "BACKUP_DAILY.cmd"
    if not launcher.is_file():
        raise RuntimeError("BACKUP_DAILY.cmd is missing.")
    if not VAULT.is_file():
        raise RuntimeError("Save your token securely first by selecting 'Remember token'.")
    command = 'cmd.exe /c "' + str(launcher) + '"'
    completed = subprocess.run(["schtasks.exe", "/Create", "/SC", "DAILY",
                                "/ST", hhmm, "/TN", TASK_NAME, "/TR", command,
                                "/F", "/IT"], capture_output=True, text=True, timeout=30)
    if completed.returncode:
        raise RuntimeError("Windows Task Scheduler rejected the task: " +
                           (completed.stderr or completed.stdout).strip()[:280])
    task_settings = ("$s=New-ScheduledTaskSettingsSet -StartWhenAvailable "
                     "-RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew; "
                     "Set-ScheduledTask -TaskName '" + TASK_NAME + "' -Settings $s | Out-Null")
    tuned = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                            "-Command", task_settings], capture_output=True, text=True, timeout=30)
    if tuned.returncode:
        return "Task installed at " + hhmm + ", but missed-run/network settings need manual review."
    return "Daily task installed for " + hhmm + " with missed-run and network checks enabled."


class BackupWindow:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("ChatGPT Local Backup")
        self.root.geometry("820x700")
        self.root.minsize(720, 620)
        self.queue = queue.Queue()
        self.worker = None
        self.session_token = None
        self.assets_downloaded = 0
        self.assets_unavailable = 0
        self.assets_excluded = 0
        self.pause = threading.Event()
        self.pause.set()
        self.stop = threading.Event()
        self.mode = tk.StringVar(value="Latest sessions (custom count)")
        self.session_count = tk.StringVar(value="250")
        self.file_type_vars = {
            key: tk.BooleanVar(value=True) for key, _name, _extensions in FILE_TYPE_OPTIONS
        }
        self.file_type_checks = []
        self.token = tk.StringVar()
        self.conversation = tk.StringVar()
        self.remember = tk.BooleanVar(value=VAULT.is_file())
        self.schedule_time = tk.StringVar(value="08:00")
        self.status = tk.StringVar(value="Ready. The existing archive will be preserved.")
        self.progress = tk.StringVar(value="No backup running")
        self._build()
        self.root.after(120, self._drain)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        root = self.root
        canvas = tk.Canvas(root, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        outer = ttk.Frame(canvas, padding=18)
        viewport = canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind("<Configure>", lambda event: canvas.configure(
            scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(
            viewport, width=event.width))
        self.canvas = canvas
        ttk.Label(outer, text="ChatGPT Local Backup", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Save your conversations and recover their available files locally.").pack(anchor="w", pady=(0, 13))
        controls = ttk.LabelFrame(outer, text="1. Choose what to back up", padding=12)
        controls.pack(fill="x")
        ttk.Label(controls, text="Backup mode").grid(row=0, column=0, sticky="w", pady=5)
        mode = ttk.Combobox(controls, state="readonly", textvariable=self.mode, values=VISIBLE_MODES, width=44)
        mode.grid(row=0, column=1, sticky="ew", padx=9)
        mode.bind("<<ComboboxSelected>>", lambda ev: self._update_mode())
        ttk.Label(controls, text="Conversation link or ID").grid(row=1, column=0, sticky="w", pady=5)
        self.single_input = ttk.Entry(controls, textvariable=self.conversation, width=48)
        self.single_input.grid(row=1, column=1, sticky="ew", padx=9)
        ttk.Label(controls, text="How many recent conversations?").grid(
            row=2, column=0, sticky="w", pady=5)
        self.limit_input = ttk.Entry(controls, textvariable=self.session_count, width=14)
        self.limit_input.grid(row=2, column=1, sticky="w", padx=9)
        ttk.Label(controls, text="Default: 250 | Example: 10 | Maximum: 10,000",
                  foreground="#555555").grid(row=3, column=1, sticky="w", padx=9)
        controls.columnconfigure(1, weight=1)
        types = ttk.LabelFrame(outer, text="2. File types to download", padding=12)
        types.pack(fill="x", pady=(9, 0))
        ttk.Label(types, text="Raw conversations, transcripts and file references are always preserved.",
                  foreground="#555555").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 7))
        for position, (key, caption, _extensions) in enumerate(FILE_TYPE_OPTIONS):
            check = ttk.Checkbutton(types, text=caption, variable=self.file_type_vars[key])
            check.grid(row=1 + position // 3, column=position % 3,
                       sticky="w", padx=(0, 12), pady=3)
            self.file_type_checks.append(check)
        action_row = 1 + (len(FILE_TYPE_OPTIONS) + 2) // 3
        ttk.Button(types, text="Select all", command=lambda: self._set_file_types(True)).grid(
            row=action_row, column=0, sticky="w", pady=(9, 0))
        ttk.Button(types, text="None (raw and text only)",
                   command=lambda: self._set_file_types(False)).grid(
            row=action_row, column=1, sticky="w", pady=(9, 0))
        account = ttk.LabelFrame(outer, text="3. Authentication (only for online backup)", padding=12)
        account.pack(fill="x", pady=12)
        ttk.Label(account, text="ChatGPT access token").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(account, textvariable=self.token, show="*", width=48).grid(row=0, column=1, sticky="ew", padx=9)
        ttk.Button(account, text="Token help", command=self._token_help).grid(row=0, column=2, padx=5)
        self.refresh_token_button = ttk.Button(account, text="Open token page",
                                               command=self._open_token_page)
        self.refresh_token_button.grid(row=0, column=3, padx=5)
        ttk.Checkbutton(account, text="Remember token securely on this Windows account",
                        variable=self.remember).grid(row=1, column=1, sticky="w", padx=9)
        ttk.Label(account, text="Never enter your token into chat or save it in a text file.",
                  foreground="#555555").grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        account.columnconfigure(1, weight=1)
        actions = ttk.LabelFrame(outer, text="4. Run and control", padding=12)
        actions.pack(fill="x", pady=(0, 10))
        bar = ttk.Frame(actions)
        bar.pack(fill="x")
        self.go = ttk.Button(bar, text="START BACKUP", command=self._start)
        self.go.pack(side="left", padx=(0, 8))
        self.pause_btn = ttk.Button(bar, text="Pause", command=self._pause, state="disabled")
        self.pause_btn.pack(side="left", padx=(0, 8))
        self.resume_btn = ttk.Button(bar, text="Resume", command=self._resume, state="disabled")
        self.resume_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = ttk.Button(bar, text="Stop safely", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left")
        ttk.Label(actions, textvariable=self.progress).pack(anchor="w", pady=(9, 0))
        self.bar = ttk.Progressbar(actions, mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=(6, 0))
        ttk.Label(outer, textvariable=self.status, wraplength=760).pack(anchor="w", pady=(0, 10))
        daily = ttk.LabelFrame(outer, text="5. Optional Windows daily backup", padding=12)
        daily.pack(fill="x", pady=(0, 11))
        ttk.Label(daily, text="Run each day at").pack(side="left")
        ttk.Entry(daily, textvariable=self.schedule_time, width=8).pack(side="left", padx=(8, 8))
        ttk.Button(daily, text="Enable daily backup", command=self._schedule).pack(side="left")
        ttk.Label(daily, text="PC must be on and signed in.", foreground="#555555").pack(side="left", padx=8)
        trace = ttk.LabelFrame(outer, text="Live status and troubleshooting (no token saved)", padding=10)
        trace.pack(fill="both", expand=True)
        self.log = tk.Text(trace, wrap="word", height=10, bg="#f8f8f8", state="disabled")
        self.log.pack(fill="both", expand=True)
        foot = ttk.Frame(outer)
        foot.pack(fill="x", pady=(9, 0))
        ttk.Button(foot, text="Export support logs", command=self._export_logs).pack(side="left")
        ttk.Button(foot, text="Open local backup folder", command=self._open_folder).pack(side="right")
        self._update_mode()

    def _open_token_page(self):
        """Open the user-requested session page; do not read browser data."""
        try:
            if not webbrowser.open_new_tab(TOKEN_PAGE_URL):
                messagebox.showinfo("Open token page", TOKEN_PAGE_URL)
        except (OSError, ValueError, webbrowser.Error):
            messagebox.showinfo("Open token page", TOKEN_PAGE_URL)

    def _offer_token_refresh(self, reason):
        """Ask only when credentials are missing, expired, or rejected."""
        if messagebox.askyesno("ChatGPT authentication required",
                               reason + "\n\nOpen the ChatGPT token page?"):
            self._open_token_page()

    def _set_file_types(self, selected):
        for value in self.file_type_vars.values():
            value.set(bool(selected))

    def _token_help(self):
        messagebox.showinfo("How to find your session token",
            "1. In Chrome, sign in to ChatGPT.\n"
            "2. Open https://chatgpt.com/api/auth/session\n"
            "3. Press Ctrl+F and find accessToken.\n"
            "4. Copy the full value after accessToken.\n"
            "5. Paste it into this window, not into chat.\n\n"
            "If the session page has changed, stop and check the current sign-in method.")

    def _update_mode(self):
        selected_mode = MODES[self.mode.get()]
        self.single_input.configure(state="normal" if selected_mode == "single" else "disabled")
        self.limit_input.configure(state="normal" if selected_mode == "latest250" else "disabled")
        selective = selected_mode in ("full", "latest250", "single")
        for check in self.file_type_checks:
            check.configure(state="normal" if selective else "disabled")
        self.refresh_token_button.configure(state="normal" if selective else "disabled")

    def _append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", datetime.datetime.now().strftime("%H:%M:%S") + "  " + str(text) + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _event(self, entry):
        self.queue.put(("event", entry))

    def _drain(self):
        try:
            while True:
                kind, value = self.queue.get_nowait()
                if kind == "event":
                    e = value
                    event_name = e.get("event", "event")
                    if event_name == "index_page":
                        self.progress.set(str(e.get("total", 0)) + " conversations indexed...")
                    elif event_name == "index_complete":
                        self.bar["maximum"] = max(1, int(e.get("total") or 1))
                        self.progress.set(str(e.get("total", 0)) + " conversations found")
                    elif event_name == "raw_scan_progress":
                        self.bar["maximum"] = max(1, int(e.get("total") or 1))
                        self.bar["value"] = int(e.get("position") or 0)
                        self.progress.set("Checking original files: " + str(e.get("position")) +
                                          " / " + str(e.get("total")))
                    elif event_name in ("conversation_complete", "conversation_checkpointed",
                                        "conversation_skipped"):
                        self.bar["value"] = int(e.get("number") or 0)
                        self.progress.set(str(e.get("number")) + " / " + str(e.get("total")) +
                                          " conversations checked; " + str(self.assets_downloaded) +
                                          " files recorded")
                    elif event_name == "asset_saved":
                        self.assets_downloaded += 1
                        self.progress.set("Downloading files: " + str(self.assets_downloaded) +
                                          " saved, " + str(self.assets_unavailable) + " unavailable")
                    elif event_name == "asset_missing":
                        self.assets_unavailable += 1
                        self.progress.set("Downloading files: " + str(self.assets_downloaded) +
                                          " saved, " + str(self.assets_unavailable) + " unavailable")
                    elif event_name == "asset_excluded":
                        self.assets_excluded += 1
                        self.progress.set("Files: " + str(self.assets_downloaded) + " saved, " +
                                          str(self.assets_unavailable) + " unavailable, " +
                                          str(self.assets_excluded) + " excluded by choice")
                    if event_name not in ("index_page", "raw_scan_progress", "asset_saved"):
                        details = {k: v for k, v in e.items() if k not in ("event", "at")}
                        self._append(event_name + " " + json.dumps(details, ensure_ascii=False))
                elif kind == "done":
                    self._append("Backup finished: " + str(value))
                    if isinstance(value, dict) and all(
                            field in value for field in ("processed", "skipped", "failed")):
                        updated = int(value["processed"])
                        cached = int(value["skipped"])
                        failed = int(value["failed"])
                        checked = updated + cached + failed
                        expected = max(checked, int(self.bar["maximum"]))
                        self.bar["maximum"] = max(1, expected)
                        self.bar["value"] = checked
                        self.progress.set(
                            f"{checked} / {expected} conversations checked "
                            f"({updated} updated, {cached} already saved, {failed} failed)")
                        generated_missing = int(value.get("generated_artifacts_missing", 0))
                        project_missing = int(value.get("project_files_missing", 0))
                        gpt_missing = int(value.get("gpt_files_missing", 0))
                        remaining = (generated_missing + project_missing + gpt_missing +
                                     int(value.get("assets_missing", 0)))
                        if remaining:
                            self.status.set(
                                "Conversation pass finished; files still unavailable: "
                                f"{generated_missing} generated artifacts, "
                                f"{project_missing} Project files, "
                                f"{gpt_missing} GPT knowledge files.")
                        elif failed:
                            self.status.set("Conversation pass finished with errors. Review the logs.")
                        else:
                            self.status.set("Conversation pass finished. Review the verification report.")
                    else:
                        self.status.set("Operation finished. Review the events above.")
                    self._idle()
                elif kind == "auth_expired":
                    self._append("Authentication rejected. Obtain a fresh token to resume.")
                    self.status.set("Token rejected. Existing backups remain unchanged.")
                    self.session_token = None
                    self._idle()
                    self._offer_token_refresh("ChatGPT rejected this account token.")
                elif kind == "error":
                    self._append("Operation stopped: " + str(value))
                    self.status.set(str(value))
                    self._idle()
        except queue.Empty:
            pass
        self.root.after(120, self._drain)

    def _idle(self):
        self.go.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")

    def _start(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Already running", "This window already has an active backup.")
            return
        mode = MODES[self.mode.get()]
        session_limit = None
        if mode == "latest250":
            try:
                session_limit = parse_session_limit(self.session_count.get())
            except ValueError as exc:
                messagebox.showerror("Invalid conversation count", str(exc))
                self.limit_input.focus_set()
                return
        cid = parse_conversation_id(self.conversation.get())
        if mode == "single" and not cid:
            messagebox.showerror("Missing conversation", "Paste the ChatGPT conversation link or ID.")
            return
        typed = self.token.get().strip()
        secret = (token_for_run(typed) if typed else
                  (self.session_token or token_for_run())).strip()
        if mode not in ("verify", "repair", "inventory") and not secret:
            self._offer_token_refresh("A ChatGPT session token is required.")
            return
        remaining = seconds_until_token_expiry(secret) if secret else None
        if mode not in ("verify", "repair", "inventory") and remaining is not None and remaining <= 0:
            self.session_token = None
            self._offer_token_refresh("The saved ChatGPT session token has expired.")
            return
        if remaining is not None and 0 < remaining < 1800:
            self._append("Your session token expires within 30 minutes. Refresh it before a long backup.")
        if self.remember.get() and secret:
            try:
                secure_token("encrypt", secret)
                self._append("Token saved using Windows account encryption.")
            except Exception as err:
                messagebox.showerror("Token storage", str(err))
                return
        if secret:
            self.session_token = secret
        self.token.set("")
        self.stop.clear()
        self.pause.set()
        self.assets_downloaded = 0
        self.assets_unavailable = 0
        self.assets_excluded = 0
        selected_file_types = tuple(
            key for key, value in self.file_type_vars.items() if value.get())
        self.bar["value"] = 0
        self.bar["maximum"] = 1  # Reset stale totals before the next run or one-chat mode.
        self.go.configure(state="disabled")
        self.pause_btn.configure(state="normal")
        self.stop_btn.configure(state="normal")
        if mode == "latest250":
            self.status.set("Backing up up to " + str(session_limit) +
                            " recent conversations. You can pause or stop safely.")
            self.progress.set("Selected recent-conversation count: " + str(session_limit))
        else:
            self.status.set("Working. You can pause or safely stop at any time.")
        def work():
            try:
                runtime = BackupRuntime(token=secret, out_dir=ARCHIVE,
                                        on_event=self._event, pause_event=self.pause,
                                        stop_event=self.stop, file_types=selected_file_types)
                self.queue.put(("done", runtime.run_mode(
                    mode, conversation_id=cid, session_limit=session_limit)))
            except AuthenticationExpired:
                self.queue.put(("auth_expired", "ChatGPT rejected the session token."))
            except (BackupStopped, RuntimeError, ValueError, OSError) as exc:
                self.queue.put(("error", type(exc).__name__ + ": " + str(exc)))
            except Exception as exc:
                try:
                    output = ARCHIVE / "diagnostics" / "crashes.log"
                    output.parent.mkdir(parents=True, exist_ok=True)
                    detail = traceback.format_exc().replace(secret, "[REDACTED]") if secret else traceback.format_exc()
                    with output.open("a", encoding="utf-8") as stream:
                        stream.write(datetime.datetime.now().isoformat() + "\n" + detail + "\n")
                except OSError:
                    pass
                self.queue.put(("error", "Unexpected error (" + type(exc).__name__ + "). See diagnostics/crashes.log."))
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _pause(self):
        self.pause.clear()
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="normal")
        self.status.set("Pausing at the next safe checkpoint...")

    def _resume(self):
        self.pause.set()
        self.resume_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal")
        self.status.set("Resumed.")

    def _stop(self):
        self.stop.set()
        self.pause.set()
        self.status.set("Stopping at the next checkpoint. Existing files are preserved.")

    def _schedule(self):
        try:
            if self.token.get().strip() and self.remember.get():
                secure_token("encrypt", self.token.get())
                self.token.set("")
            msg = schedule_daily(self.schedule_time.get().strip())
            self._append(msg)
            messagebox.showinfo("Daily backup", msg)
        except Exception as exc:
            messagebox.showerror("Cannot enable daily backup", str(exc))

    def _export_logs(self):
        diagnostic = ARCHIVE / "diagnostics"
        diagnostic.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = ROOT / ("BACKUP_SUPPORT_LOGS_" + stamp + ".zip")
        try:
            with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
                for basename in ("events.jsonl", "errors.jsonl", "crashes.log", "daily-console.log"):
                    source = diagnostic / basename
                    if source.is_file():
                        bundle.write(source, arcname=basename)
                bundle.writestr("README.txt",
                    "Diagnostic events only. No access tokens, saved credentials, "
                    "conversation transcripts or conversation raw JSON intentionally included. "
                    "Review log contents before sharing.")
            self._append("Support logs exported to " + str(destination))
            messagebox.showinfo("Diagnostics ready", "Saved to:\n" + str(destination))
        except OSError as err:
            messagebox.showerror("Cannot export diagnostics", str(err))

    def _open_folder(self):
        os.startfile(ARCHIVE)

    def _close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("Backup running", "Safely stop the backup and close the window?"):
                return
            self.stop.set()
            self.pause.set()
            self.status.set("Please allow the current operation to finish safely.")
            self.root.after(500, self._finish_close)
            return
        self.session_token = None
        self.root.destroy()

    def _finish_close(self):
        if self.worker and self.worker.is_alive():
            self.root.after(500, self._finish_close)
        else:
            self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if "--daily" in sys.argv:
        from backup_runtime import BackupRuntime
        token = token_for_run()
        if not token:
            raise SystemExit("Daily backup skipped: no saved token; open the GUI to save a token.")
        expiry = seconds_until_token_expiry(token)
        if expiry is not None and expiry <= 0:
            raise SystemExit("Daily backup skipped: saved token expired. Open START_BACKUP.cmd and enter a fresh token.")
        runtime = BackupRuntime(token=token, out_dir=ARCHIVE, on_event=lambda x: None)
        try:
            runtime.run_mode("daily")
        except AuthenticationExpired:
            raise SystemExit("Daily backup needs a fresh token. Open the GUI and enter it.")
    else:
        BackupWindow().run()
