# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""ROLE: Native bilingual CARBON presentation for the existing TALOS window.

DEPENDENCIES: Python standard library, Tkinter, reviewed local brand assets.
INVARIANTS: No collection, credential, scheduling, or archive logic is implemented here.
"""
import json
import re
import tkinter as tk
from tkinter import ttk, messagebox, font
from pathlib import Path
import webbrowser

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "brand_assets"
PREFERENCES = ROOT / "talos_ui_preferences.json"
EMAIL = "p.procyk.media@gmail.com"
LINKEDIN = "https://www.linkedin.com/in/pierre-edward-procyk-223b75305"
COPYRIGHT = "© 2026 P. Procyk. All rights reserved."
IP_NOTICE = ("Proprietary and confidential intellectual property of P. Procyk.\n"
             "Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.")

# Light tokens are the locked CARBON values; dark is a presentation adaptation using
# the same approved palette, not a new brand system.
PALETTES = {
    "light": dict(bg="#F6F7F8", surface="#FFFFFF", inset="#E7EBEF", border="#B7BEC6",
                  text="#11161E", secondary="#475569", focus="#087B9A",
                  disabled="#475569", gold="#D4AF37", hover="#F6E7B4", gold_text="#11161E"),
    "dark": dict(bg="#11161E", surface="#252D36", inset="#11161E", border="#475569",
                 text="#F6F7F8", secondary="#B7BEC6", focus="#22D3EE",
                 disabled="#B7BEC6", gold="#D4AF37", hover="#F6E7B4", gold_text="#11161E"),
}
FR = {
    "THE ETERNAL CURATOR": "LE CONSERVATEUR ÉTERNEL",
    "Local-first knowledge collection": "Collecte locale des connaissances",
    "Light": "Clair", "Dark": "Sombre", "Language": "Langue", "Appearance": "Apparence",
    "01  Backup configuration": "01  Configuration de sauvegarde",
    "Backup mode": "Mode de sauvegarde", "Conversation link or ID": "Lien ou identifiant de conversation",
    "Recent conversation count": "Nombre de conversations récentes",
    "Default: 250 · Maximum: 10,000": "Par défaut : 250 · Maximum : 10 000",
    "Full library backup": "Sauvegarde de toute la bibliothèque",
    "Latest sessions (custom count)": "Conversations récentes (nombre personnalisé)",
    "One conversation": "Une conversation",
    "Repair local incomplete transcripts": "Réparer les transcriptions locales incomplètes",
    "Verify existing archive": "Vérifier les archives existantes",
    "Projects, GPTs, plugins and skills reference inventory": "Inventaire des projets, GPT, modules et compétences",
    "02  File selection": "02  Sélection des fichiers",
    "Raw conversations, transcripts and file references are always preserved.":
        "Les conversations brutes, transcriptions et références de fichiers sont toujours conservées.",
    "Other images": "Autres images", "Other archives": "Autres archives",
    "Python / Notebooks": "Python / Notebooks", "JavaScript / TypeScript": "JavaScript / TypeScript",
    "Other code / scripts": "Autres codes / scripts", "Markdown / text": "Markdown / texte",
    "Office documents / slides": "Documents / présentations Office",
    "CSV / tabular data": "CSV / données tabulaires", "Audio / video": "Audio / vidéo",
    "Other / unknown types": "Autres types / inconnus",
    "Select all": "Tout sélectionner", "None (raw and text only)": "Aucun (brut et texte seulement)",
    "04  Authentication": "04  Authentification",
    "Required for online backup only.": "Requise pour la sauvegarde en ligne seulement.",
    "ChatGPT access token": "Jeton d’accès ChatGPT", "Token help": "Aide sur le jeton",
    "Open token page": "Ouvrir la page du jeton",
    "Remember token securely on this Windows account": "Mémoriser le jeton sur ce compte Windows",
    "Never share your token or save it in a text file.": "Ne partagez jamais votre jeton et ne l’enregistrez pas dans un fichier texte.",
    "03  Execution": "03  Exécution", "START BACKUP": "DÉMARRER LA SAUVEGARDE",
    "Pause": "Pause", "Resume": "Reprendre", "Stop safely": "Arrêter en sécurité",
    "05  Daily backup": "05  Sauvegarde quotidienne",
    "Run each day at": "Exécuter chaque jour à",
    "Enable daily backup": "Activer la sauvegarde quotidienne",
    "PC must be on and signed in.": "L’ordinateur doit être allumé et la session ouverte.",
    "06  Activity & diagnostics": "06  Activité et diagnostics",
    "Export support logs": "Exporter les journaux d’assistance",
    "Open local backup folder": "Ouvrir le dossier de sauvegarde",
    "About": "À propos", "Contact us": "Nous joindre", "Privacy": "Confidentialité",
    "License": "Licence", "Close": "Fermer",
    "Cognitive Industries": "Les Industries Cognitives",
    COPYRIGHT: "© 2026 P. Procyk. Tous droits réservés.",
    IP_NOTICE: ("Propriété intellectuelle exclusive et confidentielle de P. Procyk.\n"
                "Toute copie ou distribution non autorisée de ce fichier, par quelque moyen que ce soit, est strictement interdite."),
    "Ready. The existing archive will be preserved.": "Prêt. Les archives existantes seront conservées.",
    "No backup running": "Aucune sauvegarde en cours",
    "Conversation pass finished with errors. Review the logs.": "Collecte terminée avec des erreurs. Consultez les journaux.",
    "Conversation pass finished. Review the verification report.": "Collecte terminée. Consultez le rapport de vérification.",
    "Operation finished. Review the events above.": "Opération terminée. Consultez les événements ci-dessus.",
    "Token rejected. Existing backups remain unchanged.": "Jeton refusé. Les sauvegardes existantes restent inchangées.",
    "Working. You can pause or safely stop at any time.": "Opération en cours. Vous pouvez la suspendre ou l’arrêter en sécurité.",
    "Pausing at the next safe checkpoint...": "Mise en pause au prochain point de contrôle sécuritaire…",
    "Resumed.": "Opération reprise.",
    "Stopping at the next checkpoint. Existing files are preserved.": "Arrêt au prochain point de contrôle. Les fichiers existants sont conservés.",
    "Please allow the current operation to finish safely.": "Veuillez laisser l’opération en cours se terminer en sécurité.",
    "Already running": "Opération déjà en cours",
    "This window already has an active backup.": "Une sauvegarde est déjà active dans cette fenêtre.",
    "Invalid conversation count": "Nombre de conversations invalide",
    "Missing conversation": "Conversation manquante",
    "Paste the ChatGPT conversation link or ID.": "Collez le lien ou l’identifiant de la conversation ChatGPT.",
    "Token storage": "Stockage du jeton",
    "Daily backup": "Sauvegarde quotidienne",
    "Cannot enable daily backup": "Impossible d’activer la sauvegarde quotidienne",
    "Diagnostics ready": "Journaux prêts",
    "Cannot export diagnostics": "Impossible d’exporter les journaux",
    "Backup running": "Sauvegarde en cours",
    "Safely stop the backup and close the window?": "Arrêter la sauvegarde en sécurité et fermer la fenêtre?",
    "ChatGPT authentication required": "Authentification ChatGPT requise",
    "Open token page": "Ouvrir la page du jeton",
    "How to find your session token": "Aide à l’authentification",
    "Preferences": "Préférences",
    "Preferences could not be saved.": "Impossible d’enregistrer les préférences.",
    "TALOS is a local-first conversation and file archival utility by Cognitive Industries.":
        "TALOS est un utilitaire de sauvegarde locale de conversations et de fichiers des Industries Cognitives.",
    "Development build — not a public release.": "Version de développement — non diffusée publiquement.",
    "Support and product inquiries": "Assistance et renseignements sur le produit",
    "Data is saved to the local archive. Online collection contacts the configured source. Review support logs before sharing.":
        "Les données sont enregistrées dans les archives locales. La collecte en ligne communique avec la source configurée. Vérifiez les journaux avant de les partager.",
    "No public license is granted.": "Aucune licence publique n’est accordée.",
    "Existing source messages and diagnostic records are shown verbatim.": "Les messages de la source et les journaux techniques sont affichés tels quels.",
}
# Translate the UI-owned counters without changing the values supplied by the engine.
PATTERNS = (
    (r"^(\d+) conversations indexed\.\.\.$", r"\1 conversations indexées…"),
    (r"^(\d+) conversations found$", r"\1 conversations trouvées"),
    (r"^Checking original files: (.+)$", r"Vérification des fichiers originaux : \1"),
    (r"^(\d+ / \d+) conversations checked; (\d+) files recorded$", r"\1 conversations vérifiées; \2 fichiers enregistrés"),
    (r"^Downloading files: (\d+) saved, (\d+) unavailable$", r"Téléchargement : \1 enregistrés, \2 indisponibles"),
    (r"^Files: (\d+) saved, (\d+) unavailable, (\d+) excluded by choice$", r"Fichiers : \1 enregistrés, \2 indisponibles, \3 exclus par choix"),
    (r"^(\d+ / \d+) conversations checked \((\d+) updated, (\d+) already saved, (\d+) failed\)$",
     r"\1 conversations vérifiées (\2 mises à jour, \3 déjà enregistrées, \4 échecs)"),
    (r"^Conversation pass finished; files still unavailable: (\d+) generated artifacts, (\d+) Project files, (\d+) GPT knowledge files\.$",
     r"Collecte terminée; fichiers indisponibles : \1 artefacts générés, \2 fichiers de projets, \3 fichiers de connaissances GPT."),
    (r"^Backing up up to (\d+) recent conversations\. You can pause or stop safely\.$",
     r"Sauvegarde de \1 conversations récentes au maximum. Vous pouvez suspendre ou arrêter en sécurité."),
    (r"^Selected recent-conversation count: (\d+)$", r"Nombre de conversations récentes choisi : \1"),
    (r"^Saved to:\n(.+)$", r"Enregistré dans :\n\1"),
    (r"^Daily task installed for (\d\d:\d\d) with missed-run and network checks enabled\.$",
     r"Tâche quotidienne installée pour \1, avec contrôle réseau et rattrapage des exécutions manquées."),
)

def translate(value, language):
    if language != "fr" or not isinstance(value, str):
        return value
    if value in FR:
        return FR[value]
    for pattern, replacement in PATTERNS:
        result, count = re.subn(pattern, replacement, value)
        if count:
            return result
    return value

def load_preferences(path=None):
    path = PREFERENCES if path is None else path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid preferences")
    except (OSError, ValueError):
        data = {}
    return {"language": data.get("language") if data.get("language") in ("en","fr") else "en",
            "theme": data.get("theme") if data.get("theme") in PALETTES else "light"}

def save_preferences(language, theme, path=None):
    path = PREFERENCES if path is None else path
    if language not in ("en","fr") or theme not in PALETTES:
        raise ValueError("Invalid presentation preferences")
    pending = path.with_suffix(".part")
    pending.write_text(json.dumps({"language":language,"theme":theme}), encoding="utf-8")
    pending.replace(path)

class TalosPresentation:
    """Display existing controls and translate presentation-only values."""
    def __init__(self, window, modes, file_types):
        self.w = window
        self.root = window.root
        self.modes = tuple(modes)
        self.file_types = file_types
        self.labels = []
        self.images = {}
        prefs = load_preferences()
        self.language = tk.StringVar(value=prefs["language"])
        self.theme = tk.StringVar(value=prefs["theme"])
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")
        installed = set(font.families(self.root))
        self.body = "Inter" if "Inter" in installed else "Segoe UI"
        self.display = "Orbitron" if "Orbitron" in installed else "Segoe UI"
        self.mono = "JetBrains Mono" if "JetBrains Mono" in installed else "Consolas"
        self.mode_display = tk.StringVar()
        self.progress_display = tk.StringVar()
        self.status_display = tk.StringVar()
        self.root.title("TALOS — Cognitive Industries")
        self.root.geometry(f"{min(1160,self.root.winfo_screenwidth()-60)}x{min(900,self.root.winfo_screenheight()-110)}")
        self.root.minsize(820, 620)
        self._build()
        self._apply_theme()
        self._apply_language()
        self.w.mode.trace_add("write", lambda *_: self._sync_mode())
        self.w.status.trace_add("write", lambda *_: self._sync_status())
        self.w.progress.trace_add("write", lambda *_: self._sync_status())
        self.w._update_mode()

    def tr(self, text):
        return translate(text, self.language.get())

    def label(self, parent, text, style="Card.TLabel", **kw):
        widget = ttk.Label(parent, text=self.tr(text), style=style, **kw)
        self.labels.append((widget, text))
        return widget

    def button(self, parent, text, command, style="TButton", **kw):
        widget = ttk.Button(parent, text=self.tr(text), command=command, style=style, **kw)
        self.labels.append((widget, text))
        return widget

    def check(self, parent, text, variable):
        widget = ttk.Checkbutton(parent, text=self.tr(text), variable=variable, style="Card.TCheckbutton")
        self.labels.append((widget, text))
        return widget

    def panel(self, parent, heading):
        border = ttk.Frame(parent, style="Edge.TFrame", padding=1)
        border.pack(fill="x", pady=(0, 8))
        frame = ttk.Frame(border, style="Card.TFrame", padding=10)
        frame.pack(fill="both", expand=True)
        self.label(frame, heading, "Heading.TLabel").pack(anchor="w", pady=(0,8))
        return frame

    def _image(self, name):
        if name not in self.images:
            self.images[name] = tk.PhotoImage(master=self.root, file=str(ASSETS / name))
        return self.images[name]

    def _build(self):
        w = self.w
        header = ttk.Frame(self.root, style="Card.TFrame", padding=(16,5))
        header.pack(fill="x")
        ttk.Label(header, image=self._image("talos-ui.png"), style="Card.TLabel").pack(side="left", padx=(0,16))
        identity = ttk.Frame(header, style="Card.TFrame")
        identity.pack(side="left", fill="x", expand=True)
        self.label(identity, "THE ETERNAL CURATOR", "Display.TLabel").pack(anchor="w")
        self.label(identity, "Local-first knowledge collection", "Muted.TLabel").pack(anchor="w", pady=(4,0))
        controls = ttk.Frame(header, style="Card.TFrame")
        controls.pack(side="right", anchor="n")
        self.label(controls,"Language","Muted.TLabel").grid(row=0,column=0,sticky="w")
        self.label(controls,"Appearance","Muted.TLabel").grid(row=0,column=1,sticky="w",padx=(8,0))
        lang = self.language_picker = ttk.Combobox(controls, values=("EN","FR"), state="readonly", width=5)
        lang.set(self.language.get().upper())
        lang.grid(row=1,column=0,sticky="ew")
        lang.bind("<<ComboboxSelected>>", lambda _: self._change_language(lang.get().lower()))
        self.theme_picker = ttk.Combobox(controls,state="readonly",width=8)
        self.theme_picker.grid(row=1,column=1,padx=(8,0),sticky="ew")
        self.theme_picker.bind("<<ComboboxSelected>>", self._change_theme)
        ttk.Frame(self.root,style="Gold.TFrame",height=2).pack(fill="x")
        footer = ttk.Frame(self.root,style="Card.TFrame",padding=(16,6))
        footer.pack(side="bottom",fill="x")
        ttk.Label(footer,image=self._image("ci-ui.png"),style="Corporate.TLabel").pack(side="right",padx=(8,0))
        foot_left = ttk.Frame(footer,style="Card.TFrame")
        foot_left.pack(side="left",fill="x",expand=True)
        links=ttk.Frame(foot_left,style="Card.TFrame")
        links.pack(anchor="w")
        for name in ("About","Contact us","Privacy","License"):
            self.button(links,name,lambda n=name:self._information(n),"Link.TButton").pack(side="left",padx=(0,8))
        contact=ttk.Frame(foot_left,style="Card.TFrame")
        contact.pack(anchor="w")
        self.button(contact,EMAIL,lambda:webbrowser.open("mailto:"+EMAIL),"Link.TButton").pack(side="left")
        self.button(contact,"LinkedIn",lambda:webbrowser.open(LINKEDIN),"Link.TButton").pack(side="left",padx=(8,0))
        self.label(foot_left,COPYRIGHT,"Muted.TLabel").pack(anchor="w")
        ttk.Frame(self.root,style="Edge.TFrame",height=1).pack(side="bottom",fill="x")
        body=ttk.Frame(self.root,style="TFrame")
        body.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(body,highlightthickness=0,borderwidth=0)
        w.canvas=self.canvas
        bar=ttk.Scrollbar(body,orient="vertical",command=self.canvas.yview)
        bar.pack(side="right",fill="y")
        self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.configure(yscrollcommand=bar.set)
        outer=ttk.Frame(self.canvas,style="TFrame",padding=(16,12))
        viewport=self.canvas.create_window((0,0),window=outer,anchor="nw")
        outer.bind("<Configure>",lambda _:self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        left=ttk.Frame(outer,style="TFrame")
        right=ttk.Frame(outer,style="TFrame")
        def arrange(event):
            self.canvas.itemconfigure(viewport,width=event.width)
            wide=event.width>=900
            outer.columnconfigure(0,weight=6)
            outer.columnconfigure(1,weight=5 if wide else 0)
            left.grid(row=0,column=0,sticky="nsew",padx=(0,8 if wide else 0))
            right.grid(row=0 if wide else 1,column=1 if wide else 0,sticky="nsew")
        self.canvas.bind("<Configure>",arrange)
        def wheel(event):
            if isinstance(event.widget,(ttk.Combobox,tk.Text)):
                return
            self.canvas.yview_scroll(-int(event.delta/120),"units")
        self.root.bind("<MouseWheel>",wheel,add="+")
        p=self.panel(left,"01  Backup configuration")
        self.label(p,"Backup mode").pack(anchor="w")
        self.mode_picker=ttk.Combobox(p,textvariable=self.mode_display,state="readonly")
        self.mode_picker.pack(fill="x",pady=(3,8))
        self.mode_picker.bind("<<ComboboxSelected>>",self._select_mode)
        self.label(p,"Conversation link or ID").pack(anchor="w")
        w.single_input=ttk.Entry(p,textvariable=w.conversation)
        w.single_input.pack(fill="x",pady=(3,8))
        self.label(p,"Recent conversation count").pack(anchor="w")
        w.limit_input=ttk.Entry(p,textvariable=w.session_count,width=14)
        w.limit_input.pack(anchor="w",pady=(3,4))
        self.label(p,"Default: 250 · Maximum: 10,000","Muted.TLabel").pack(anchor="w")
        p=self.panel(left,"02  File selection")
        self.label(p,"Raw conversations, transcripts and file references are always preserved.",
                   "Muted.TLabel",wraplength=380).pack(anchor="w",pady=(0,8))
        types=ttk.Frame(p,style="Card.TFrame")
        types.pack(fill="x")
        for i,(key,caption,_) in enumerate(self.file_types):
            item=self.check(types,caption,w.file_type_vars[key])
            item.grid(row=i//2,column=i%2,sticky="w",pady=2,padx=(0,6))
            w.file_type_checks.append(item)
        types.columnconfigure(0,weight=1)
        types.columnconfigure(1,weight=1)
        actions=ttk.Frame(p,style="Card.TFrame")
        actions.pack(fill="x",pady=(8,0))
        self.button(actions,"Select all",lambda:w._set_file_types(True)).pack(side="left",padx=(0,6))
        self.button(actions,"None (raw and text only)",lambda:w._set_file_types(False)).pack(side="left")
        p=self.panel(right,"03  Execution")
        w.go=self.button(p,"START BACKUP",w._start,"Primary.TButton")
        w.go.pack(fill="x",pady=(0,8))
        actions=ttk.Frame(p,style="Card.TFrame")
        actions.pack(fill="x")
        w.pause_btn=self.button(actions,"Pause",w._pause,state="disabled")
        w.resume_btn=self.button(actions,"Resume",w._resume,state="disabled")
        w.stop_btn=self.button(actions,"Stop safely",w._stop,state="disabled")
        for item in (w.pause_btn,w.resume_btn,w.stop_btn):
            item.pack(side="left",fill="x",expand=True,padx=2)
        ttk.Label(p,textvariable=self.progress_display,style="Readout.TLabel",wraplength=360).pack(anchor="w",pady=(12,5))
        w.bar=ttk.Progressbar(p,mode="determinate",maximum=100,style="Carbon.Horizontal.TProgressbar")
        w.bar.pack(fill="x",pady=(0,8))
        ttk.Label(p,textvariable=self.status_display,style="Muted.TLabel",wraplength=360).pack(anchor="w")
        p=self.panel(right,"04  Authentication")
        self.label(p,"Required for online backup only.","Muted.TLabel").pack(anchor="w")
        self.label(p,"ChatGPT access token").pack(anchor="w",pady=(6,0))
        ttk.Entry(p,textvariable=w.token,show="*").pack(fill="x",pady=(3,5))
        self.check(p,"Remember token securely on this Windows account",w.remember).pack(anchor="w")
        actions=ttk.Frame(p,style="Card.TFrame")
        actions.pack(anchor="w",pady=(6,0))
        self.button(actions,"Token help",w._token_help).pack(side="left",padx=(0,6))
        w.refresh_token_button=self.button(actions,"Open token page",w._open_token_page)
        w.refresh_token_button.pack(side="left")
        self.label(p,"Never share your token or save it in a text file.","Muted.TLabel",wraplength=390).pack(anchor="w",pady=(6,0))
        p=self.panel(right,"05  Daily backup")
        self.label(p,"Run each day at").pack(anchor="w")
        row=ttk.Frame(p,style="Card.TFrame")
        row.pack(fill="x",pady=(4,8))
        ttk.Entry(row,textvariable=w.schedule_time,width=8).pack(side="left",padx=(0,8))
        self.button(row,"Enable daily backup",w._schedule).pack(side="left")
        self.label(p,"PC must be on and signed in.","Muted.TLabel",wraplength=360).pack(anchor="w")
        p=self.panel(right,"06  Activity & diagnostics")
        logs=ttk.Frame(p,style="Card.TFrame")
        logs.pack(fill="both",expand=True)
        w.log=tk.Text(logs,wrap="word",height=9,width=1,state="disabled",font=(self.mono,9),relief="flat",padx=8,pady=8)
        scroll=ttk.Scrollbar(logs,orient="vertical",command=w.log.yview)
        w.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        w.log.pack(side="left",fill="both",expand=True)
        self.label(p,"Existing source messages and diagnostic records are shown verbatim.",
                   "Muted.TLabel",wraplength=360).pack(anchor="w",pady=(6,8))
        self.button(p,"Export support logs",w._export_logs).pack(fill="x",pady=(0,4))
        self.button(p,"Open local backup folder",w._open_folder).pack(fill="x")
        self.root.iconbitmap(str(ASSETS/"talos.ico"))

    def _apply_theme(self):
        c=PALETTES[self.theme.get()]
        s=self.style
        self.root.configure(bg=c["bg"])
        for name,bg in (("TFrame",c["bg"]),("Card.TFrame",c["surface"]),("Edge.TFrame",c["border"]),("Gold.TFrame",c["gold"])):
            s.configure(name,background=bg)
        for name,fg,family,size,weight in (
            ("Card.TLabel",c["text"],self.body,10,"normal"),
            ("Muted.TLabel",c["secondary"],self.body,9,"normal"),
            ("Heading.TLabel",c["text"],self.body,11,"bold"),
            ("Display.TLabel",c["text"],self.display,16,"bold"),
            ("Readout.TLabel",c["focus"],self.mono,9,"normal")):
            s.configure(name,background=c["surface"],foreground=fg,font=(family,size,weight))
        s.configure("Corporate.TLabel",background="#FFFFFF",padding=4)
        s.configure("TButton",background=c["inset"],foreground=c["text"],bordercolor=c["border"],padding=(8,5),font=(self.body,9))
        s.map("TButton",background=[("disabled",c["inset"]),("active",c["border"])],
              foreground=[("disabled",c["disabled"])],bordercolor=[("focus",c["focus"])])
        s.configure("Primary.TButton",background=c["gold"],foreground=c["gold_text"],bordercolor="#B58C2A",padding=(12,10),font=(self.body,11,"bold"))
        s.map("Primary.TButton",background=[("disabled",c["inset"]),("active",c["hover"])],
              foreground=[("disabled",c["disabled"]),("!disabled",c["gold_text"])],
              bordercolor=[("focus",c["focus"])])
        s.configure("Link.TButton",background=c["surface"],foreground=c["focus"],borderwidth=0,padding=(2,2),font=(self.body,9))
        s.configure("Card.TCheckbutton",background=c["surface"],foreground=c["text"],font=(self.body,9),indicatorcolor=c["surface"])
        s.map("Card.TCheckbutton",background=[("active",c["surface"])],foreground=[("disabled",c["disabled"])],
              indicatorcolor=[("selected",c["gold"]),("!selected",c["inset"])])
        for name in ("TEntry","TCombobox"):
            s.configure(name,fieldbackground=c["surface"],background=c["inset"],foreground=c["text"],
                        bordercolor=c["border"],insertcolor=c["text"],arrowcolor=c["text"],padding=4,font=(self.body,10))
            s.map(name,fieldbackground=[("disabled",c["inset"]),("readonly",c["surface"])],
                  foreground=[("disabled",c["disabled"]),("readonly",c["text"])],
                  bordercolor=[("focus",c["focus"])])
        self.root.option_add("*TCombobox*Listbox.background",c["surface"])
        self.root.option_add("*TCombobox*Listbox.foreground",c["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground",c["gold"])
        self.root.option_add("*TCombobox*Listbox.selectForeground",c["gold_text"])
        s.configure("Carbon.Horizontal.TProgressbar",troughcolor=c["inset"],background=c["focus"],bordercolor=c["border"],lightcolor=c["focus"],darkcolor=c["focus"],thickness=8)
        s.configure("Vertical.TScrollbar",background=c["border"],troughcolor=c["inset"],bordercolor=c["border"],arrowcolor=c["text"])
        self.canvas.configure(bg=c["bg"])
        self.w.log.configure(bg=c["inset"],fg=c["text"],insertbackground=c["text"],selectbackground=c["gold"],selectforeground=c["gold_text"])

    def _apply_language(self):
        for widget, source in self.labels:
            widget.configure(text=self.tr(source))
        self.mode_picker.configure(values=tuple(self.tr(m) for m in self.modes))
        self.theme_picker.configure(values=(self.tr("Light"),self.tr("Dark")))
        self.theme_picker.set(self.tr("Light" if self.theme.get()=="light" else "Dark"))
        self.language_picker.set(self.language.get().upper())
        self._sync_mode()
        self._sync_status()

    def _sync_mode(self):
        self.mode_display.set(self.tr(self.w.mode.get()))

    def _select_mode(self, _event=None):
        selected=self.mode_picker.current()
        if 0 <= selected < len(self.modes):
            self.w.mode.set(self.modes[selected])
            self.w._update_mode()

    def _sync_status(self):
        self.status_display.set(self.tr(self.w.status.get()))
        self.progress_display.set(self.tr(self.w.progress.get()))

    def _persist(self):
        try:
            save_preferences(self.language.get(),self.theme.get())
        except OSError:
            self.dialog("showwarning","Preferences","Preferences could not be saved.")

    def _change_language(self, language):
        self.language.set(language)
        self._apply_language()
        self._persist()

    def _change_theme(self, _event=None):
        self.theme.set("dark" if self.theme_picker.current()==1 else "light")
        self._apply_theme()
        self.theme_picker.set(self.tr("Dark" if self.theme.get()=="dark" else "Light"))
        self._persist()

    def dialog(self, operation, title, body):
        return getattr(messagebox,operation)(self.tr(title),self.tr(body),parent=self.root)

    def _information(self, section):
        modal=tk.Toplevel(self.root)
        modal.title(self.tr(section))
        modal.transient(self.root)
        modal.resizable(False,False)
        frame=ttk.Frame(modal,style="Card.TFrame",padding=20)
        frame.pack(fill="both",expand=True)
        ttk.Label(frame,image=self._image("talos-ui.png"),style="Card.TLabel").pack(anchor="w")
        ttk.Label(frame,text=self.tr(section),style="Heading.TLabel").pack(anchor="w",pady=(8,6))
        texts={
            "About": ("TALOS is a local-first conversation and file archival utility by Cognitive Industries.","Development build — not a public release."),
            "Contact us": ("Support and product inquiries",),
            "Privacy": ("Data is saved to the local archive. Online collection contacts the configured source. Review support logs before sharing.",),
            "License": (COPYRIGHT,IP_NOTICE,"No public license is granted."),
        }
        for line in texts[section]:
            ttk.Label(frame,text=self.tr(line),style="Card.TLabel",wraplength=440,justify="left").pack(anchor="w",pady=(0,8))
        ttk.Button(frame,text=EMAIL,command=lambda:webbrowser.open("mailto:"+EMAIL),style="Link.TButton").pack(anchor="w")
        ttk.Button(frame,text="LinkedIn — Pierre-Edward Procyk",command=lambda:webbrowser.open(LINKEDIN),style="Link.TButton").pack(anchor="w")
        ttk.Label(frame,text=self.tr(COPYRIGHT),style="Muted.TLabel").pack(anchor="w",pady=(8,4))
        ttk.Label(frame,image=self._image("ci-ui.png"),style="Corporate.TLabel").pack(anchor="e")
        ttk.Button(frame,text=self.tr("Close"),command=modal.destroy).pack(anchor="e",pady=(8,0))
        modal.bind("<Escape>",lambda _:modal.destroy())
        modal.grab_set()
