<!-- © 2026 P. Procyk. All rights reserved.
Proprietary and confidential intellectual property of P. Procyk.
Unauthorized copying or distribution of this file, via any medium, is strictly prohibited. -->

<div align="center">
<img src="brand_assets/talos-source.png" width="220" alt="TALOS">
<h1>User guide / Guide d'utilisation</h1>
<img src="carbon_ui/materials/ci-header.png" width="210" alt="Cognitive Industries">
</div>

[English](#english) · [Français](#français) · [Security / Sécurité](SECURITY.md)

## English

### 1. Installation and first launch

- Windows and Python 3.12 are the qualified environment. Obtain an authorized source copy in a writable folder; ensure sufficient free disk space.
- From the application directory, create a virtual environment with `python -m venv .venv`, then run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- Launch with `.\.venv\Scripts\python.exe talos_carbon.py`. With the correct environment activated, double-click `START_TALOS_CARBON.cmd`; `START_BACKUP.cmd` opens the native fallback.
- Choose EN or FR and light or dark appearance in the header. Preferences are saved locally. Expand or collapse navigation inside the sidebar.
- This is a private development build, not an installer. Approved fonts may be absent on another computer; the interface can fall back to Windows fonts.

### 2. First backup

Only collect information you are authorized to access, using service-permitted methods. For account access, use the existing native authentication controls and never share credentials with support, an AI chat or a third party. Do not attempt to circumvent source restrictions.

1. Open Collection and choose the recent-conversations mode.
2. Enter a small count, such as 10, or choose One conversation and identify an authorized conversation.
3. In File selection, choose the desired file categories.
4. Start backup and monitor execution status and diagnostics.
5. Wait for completion, then choose Verify existing archive. Open the local backup folder and inspect several transcripts and actual files.

### 3. Operation modes

| Mode | Behaviour |
|---|---|
| Full library backup | Index accessible conversations and save new or changed records |
| Latest sessions (custom count) | Select 1–10,000 conversations; default 250 |
| One conversation | Collect one specified conversation |
| Repair local incomplete transcripts | Rebuild readable transcripts from existing raw JSON, offline |
| Verify existing archive | Inspect local integrity and recorded missing files, offline |
| Projects, GPTs, plugins and skills reference inventory | Build a reference inventory from saved conversations; accessible associated resources may be collected in online modes |

File filters apply to downloadable assets; raw conversations, transcripts and references remain preserved. Select all restores every category; None retains raw and text only. Existing downloaded originals are not deleted by changing the filters.

Pause waits for a safe checkpoint. Resume continues the operation. Stop safely preserves completed work. Do not terminate the process or move the archive during a write.

### 4. Daily backup

In Daily backup, select a time in 24-hour format and enable the existing scheduled operation. The default daily conversation count is 250, separate from the manual recent-session count. Scheduling uses Windows Task Scheduler and the existing native access configuration. Confirm the task runs under the intended Windows account and that its Python environment is available. The machine must be available at run time. Authentication expiry or source availability can prevent a run. Use Diagnostics to review results; do not assume a task registration means a successful backup.

### 5. Files and recovery

All paths are relative to the TALOS installation folder.

| Path | Purpose |
|---|---|
| `chatgpt_full_archive/conversations/` | Conversation directories and downloaded resources |
| `raw_dag.json` | Original conversation record |
| `transcript.md` | Readable transcript |
| `transcript_full.md` | Enhanced transcript when available |
| `assets_manifest.json` | File references and recorded availability |
| `generated_artifacts_manifest.json` | Generated-file records |
| `chatgpt_full_archive/diagnostics/` | Local operational diagnostics |
| `talos_ui_preferences.json` | Local appearance and language settings |
| `backup_token.dpapi` | Sensitive Windows-account-protected credential storage, when enabled |

Back up the archive separately to storage you control, after stopping active writes. Do not delete raw JSON to repair a transcript. Use Repair, then Verify. The archive is not an encrypted vault merely because credentials use Windows account protection.

### 6. Troubleshooting and debugging

| Symptom | Action |
|---|---|
| Application does not launch | Run `python --version` and `python -m pip show PySide6 Pillow` in the chosen environment. Install requirements in that environment; try the native fallback. |
| CARBON window blank or closes | Try the native fallback. Record Windows and Python versions, the exact symptom and sanitized error output. Desktop shutdown stability remains a pre-beta qualification item. |
| Access denied or session expired | Confirm source account permissions and service availability; use authorized authentication controls. Do not bypass restrictions. |
| Missing attachment | Check whether it was excluded, deleted or unavailable. A reference does not prove the file was recovered. |
| Missing transcript | Use local repair, followed by verification. Preserve raw JSON. |
| Backup seems stalled | Review diagnostics and allow the current operation to reach a checkpoint; use Stop safely if necessary. |
| Duplicate concern | Repeat a small backup and compare saved conversation identifiers and verification results. |
| Daily backup did not run | Review Task Scheduler history, Python environment, power/network conditions and local logs. |
| Disk space low | Stop safely; copy the archive to secure storage before making any changes. |
| Text appears in a fallback font | Install the approved fonts through an authorized source if desired; font fallback does not change archival behaviour. |

For support, use Export support logs and review the resulting ZIP yourself before sending. Remove all conversation content, personal identifiers, file URLs, credentials and other sensitive information. Never share the credential vault or a browser session.

### 7. Questions and answers

**Does TALOS guarantee recovery of every attachment?** No. Deleted, inaccessible, expired or corrupted source files can remain unavailable.

**Does it delete original conversations?** Its intended operation is local preservation, not source deletion.

**Does it work offline?** Existing files are readable offline. Local repair and verification do not require online collection.

**Is it an official ChatGPT product?** No. TALOS is independent proprietary software. Source interfaces can change.

**Can I share this build?** Only with explicit owner authorization. The repository remains private and public beta release is not yet authorized.

**Can I use SOVEREIGN KEEP now?** It is the intended complementary knowledge-management system; integration remains a separate development objective.

**How do I report a defect?** Provide the affected build or commit, environment, reproduction steps, expected and observed results, and reviewed, sanitized diagnostics. Contact the owner using the links below.

---

## Français

### 1. Installation et premier démarrage

- L'environnement qualifié est Windows avec Python 3.12. Obtenez une copie autorisée du code dans un dossier accessible en écriture et prévoyez suffisamment d'espace disque.
- Dans le dossier de l'application, exécutez `python -m venv .venv`, puis `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- Lancez `.\.venv\Scripts\python.exe talos_carbon.py`. Avec le bon environnement Python activé, `START_TALOS_CARBON.cmd` ouvre CARBON; `START_BACKUP.cmd` ouvre l'interface native de secours.
- Choisissez FR ou EN et le thème clair ou sombre. Les préférences sont enregistrées localement. Le menu latéral peut être réduit.
- Il s'agit d'une version privée en développement, et non d'un installateur public. Des polices de remplacement peuvent être utilisées si les polices approuvées ne sont pas installées.

### 2. Première sauvegarde

Ne collectez que les données auxquelles vous avez un accès autorisé, par des méthodes permises par le service. Utilisez les contrôles d'authentification natifs existants; ne communiquez jamais vos identifiants à un tiers, au soutien ou dans une conversation avec une IA.

1. Ouvrez la collecte et choisissez les conversations récentes.
2. Entrez un petit nombre, par exemple 10, ou sélectionnez une conversation autorisée.
3. Choisissez les catégories de fichiers à conserver.
4. Démarrez et surveillez l'état de l'exécution et les journaux.
5. À la fin, vérifiez les archives et ouvrez le dossier local pour contrôler quelques transcriptions et fichiers réels.

### 3. Modes de fonctionnement

| Mode | Fonction |
|---|---|
| Bibliothèque complète | Indexer les conversations accessibles et conserver les nouvelles données ou les modifications |
| Conversations récentes | De 1 à 10 000 conversations; 250 par défaut |
| Une conversation | Conserver une conversation déterminée |
| Réparation locale | Reconstituer les transcriptions à partir des données JSON existantes, hors ligne |
| Vérification | Vérifier l'intégrité locale et les fichiers manquants, hors ligne |
| Inventaire | Indexer les références aux projets, GPT, modules et compétences; les ressources accessibles peuvent être collectées dans les modes en ligne |

Les filtres déterminent les catégories de fichiers à télécharger. Les conversations brutes, transcriptions et références sont conservées. Tout sélectionner réactive les catégories; Aucun conserve les données brutes et le texte. Les originaux déjà téléchargés ne sont pas supprimés.

La pause attend un point de contrôle sécuritaire; Reprendre poursuit l'opération; Arrêter en sécurité préserve les données complétées. Ne fermez pas brutalement le processus pendant une écriture.

### 4. Sauvegarde quotidienne

Choisissez l'heure au format 24 heures et activez la planification quotidienne existante. La limite quotidienne par défaut est de 250 conversations, indépendamment du nombre choisi pour une sauvegarde manuelle. Vérifiez la tâche dans le Planificateur de tâches Windows, le compte utilisé et la disponibilité de l'environnement Python. Une expiration de l'authentification ou une indisponibilité de la source peut empêcher l'exécution. Consultez les journaux pour confirmer les résultats.

### 5. Données et récupération

Les chemins sont relatifs au dossier d'installation.

| Chemin | Rôle |
|---|---|
| `chatgpt_full_archive/conversations/` | Conversations et ressources téléchargées |
| `raw_dag.json` | Données originales de conversation |
| `transcript.md` | Transcription lisible |
| `transcript_full.md` | Transcription enrichie, lorsqu'elle est disponible |
| `assets_manifest.json` | Références et disponibilité des fichiers |
| `generated_artifacts_manifest.json` | Inventaire des artefacts générés |
| `chatgpt_full_archive/diagnostics/` | Journaux locaux |
| `talos_ui_preferences.json` | Préférences locales |
| `backup_token.dpapi` | Données d'authentification sensibles protégées par le compte Windows, si activé |

Conservez une copie distincte des archives sur un stockage sécurisé, après avoir arrêté les écritures actives. Ne supprimez pas les données JSON pour réparer une transcription. Utilisez la réparation puis la vérification. La protection des identifiants ne signifie pas que l'ensemble des archives est chiffré.

### 6. Dépannage

| Problème | Intervention |
|---|---|
| L'application ne démarre pas | Vérifiez `python --version` et `python -m pip show PySide6 Pillow` dans le bon environnement. Installez les dépendances et essayez l'interface native. |
| Fenêtre CARBON vide ou fermeture inattendue | Utilisez l'interface native; notez les versions, le symptôme et les erreurs expurgées. La stabilité de fermeture reste à qualifier avant diffusion. |
| Accès refusé ou session expirée | Vérifiez vos autorisations et la disponibilité du service. Ne contournez pas les restrictions. |
| Fichier manquant | Vérifiez s'il est exclu, supprimé ou inaccessible. Une référence ne prouve pas sa récupération. |
| Transcription manquante | Réparez et vérifiez localement; conservez le JSON brut. |
| Sauvegarde bloquée | Consultez les journaux, attendez un point de contrôle et utilisez l'arrêt sécuritaire. |
| Doublons soupçonnés | Répétez un petit test et comparez les identifiants et résultats de vérification. |
| Sauvegarde quotidienne absente | Vérifiez l'historique du Planificateur, Python, l'alimentation, le réseau et les journaux locaux. |
| Disque presque plein | Arrêtez en sécurité et protégez une copie des archives avant toute modification. |
| Police de remplacement | Installez les polices approuvées à partir d'une source autorisée, si désiré. |

Exportez les journaux d'assistance uniquement après les avoir examinés et expurgés. Ne communiquez jamais de données de conversation privées, d'identifiants, de liens de fichiers sensibles ou de coffre d'authentification.

### 7. Questions et réponses

**Tous les fichiers sont-ils récupérables?** Non. Les fichiers supprimés, expirés, corrompus ou inaccessibles peuvent demeurer indisponibles.

**Les conversations originales sont-elles supprimées?** La fonction prévue est la préservation locale, non la suppression à la source.

**Puis-je travailler hors ligne?** Oui, pour lire les fichiers existants et effectuer la réparation et la vérification locales.

**Est-ce un produit officiel de ChatGPT?** Non. TALOS est un logiciel propriétaire indépendant. Les interfaces de la source peuvent évoluer.

**Puis-je distribuer cette version?** Seulement avec l'autorisation explicite du propriétaire. Le dépôt reste privé.

**SOVEREIGN KEEP est-il intégré?** Il s'agit du système complémentaire prévu; son intégration demeure un objectif distinct.

**Comment signaler un problème?** Indiquez la version ou le commit, l'environnement, les étapes de reproduction, le résultat attendu, le résultat observé et les journaux expurgés.

---

<div align="center">
<img src="carbon_ui/materials/ci-header.png" alt="Les Industries Cognitives" width="220">

Pierre-Edward Procyk · Cognitive Industries / Les Industries Cognitives

[p.procyk.media@gmail.com](mailto:p.procyk.media@gmail.com) · [LinkedIn](https://www.linkedin.com/in/pierre-edward-procyk-223b75305)

© 2026 P. Procyk. All rights reserved. / Tous droits réservés.
</div>
