# TALOS

**The Eternal Curator — Autonomous Knowledge Collection Engine.**

A proprietary local-first AI conversation backup and portable knowledge archive from Cognitive Industries. TALOS is the knowledge collector for SOVEREIGN KEEP (AES). This initial source baseline is derived from the existing ChatGPT Local Backup application.

## Current capabilities
- Selective, full-library and single-conversation backups.
- Local JSON and Markdown preservation; asset recovery and verification.
- Local archive repair and project/GPT reference inventory.

## Local setup
Windows with Python 3.10 or newer and Tkinter. Install the optional image support with `python -m pip install -r requirements.txt`. Open `START_BACKUP.cmd` to launch the existing GUI. Keep archives and authentication data local. The online backend is not a stable public API; availability and asset coverage are not guaranteed.

## Development
Run the local regression suite with `python -m unittest test_backup_runtime test_selective_backup test_asset_recovery test_rich_session_renderer test_merge_recovery`.

## Privacy and intellectual property
This repository is intended to contain application code and synthetic tests only, never personal conversation archives, tokens, real user assets or browser profiles. The original application and archive remain separate. All rights reserved. No public license is granted.
