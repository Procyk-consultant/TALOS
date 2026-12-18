# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Safely reconcile independently recovered conversations into a local archive.

Never replace an existing conversation, and never merge while an active writer
holds the archive lock. Source recovery files are always retained.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backup_runtime import archive_lock, atomic_json, file_hash

UUID = re.compile(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})$")


def inventory(directory, verify_graph=True):
    output = {}
    for folder in sorted(directory.iterdir()) if directory.is_dir() else ():
        if not folder.is_dir():
            continue
        match = UUID.search(folder.name)
        raw = folder / "raw_dag.json"
        if not match or not raw.is_file():
            continue
        cid = match.group(1)
        if cid in output:
            raise ValueError("Duplicate conversation identity in " + str(directory))
        if verify_graph:
            payload = json.loads(raw.read_text(encoding="utf-8"))
            if str(payload.get("conversation_id") or payload.get("id")) != cid:
                raise ValueError("Conversation identity mismatch in " + str(folder))
            if not isinstance(payload.get("mapping"), dict) or not payload["mapping"]:
                raise ValueError("Missing original DAG graph in " + str(folder))
        output[cid] = folder
    return output


def compare_contents(source, target):
    paths = [p for p in source.rglob("*") if p.is_file()]
    mismatched = []
    for file in paths:
        peer = target / file.relative_to(source)
        if not peer.is_file() or file_hash(file) != file_hash(peer):
            mismatched.append(str(file.relative_to(source)))
    return mismatched


def reconcile(primary, recovery, commit=False):
    primary = Path(primary)
    recovery = Path(recovery)
    main_dir = primary / "conversations"
    stage_dir = recovery / "conversations"
    if not stage_dir.is_dir():
        raise FileNotFoundError("Recovery conversations folder missing")
    sources = inventory(stage_dir)
    if commit:
        primary.mkdir(parents=True, exist_ok=True)
    def evaluate_and_commit():
        targets = inventory(main_dir, verify_graph=False)
        if commit:
            main_dir.mkdir(parents=True, exist_ok=True)
        counts = {"source_ids": len(sources), "already_present": 0,
                  "copied": 0, "conflicting_existing": 0,
                  "not_copied": 0}
        for cid, folder in sources.items():
            if cid in targets:
                counts["already_present"] += 1
                if compare_contents(folder, targets[cid]):
                    counts["conflicting_existing"] += 1
                continue
            counts["not_copied"] += 1
            if not commit:
                continue
            target = main_dir / folder.name
            if target.exists():
                raise FileExistsError("Target directory already exists: " + target.name)
            incoming_root = primary / ".recovery_incoming"
            incoming_root.mkdir(parents=True, exist_ok=True)
            pending = incoming_root / ("entry_" + uuid.uuid4().hex)
            try:
                shutil.copytree(folder, pending)
                if compare_contents(folder, pending):
                    raise IOError("Staged copy did not match original bytes")
                if target.exists():
                    raise FileExistsError("Unexpected destination during final rename")
                os.rename(pending, target)
                targets[cid] = target
                counts["copied"] += 1
                counts["not_copied"] -= 1
            finally:
                if pending.exists():
                    shutil.rmtree(pending)
        counts["complete_recovered_ids_in_primary"] = all(cid in targets for cid in sources)
        return counts
    if commit:
        with archive_lock(primary):
            report = evaluate_and_commit()
    else:
        report = evaluate_and_commit()
    report.update({"at_utc": datetime.now(timezone.utc).isoformat(),
                   "executed": bool(commit), "sources_preserved": True})
    atomic_json(recovery / ("merge_report.json" if commit else "merge_preview.json"), report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", default=str(Path(__file__).resolve().parent / "chatgpt_full_archive"))
    parser.add_argument("--recovery", default=str(Path(__file__).resolve().parent / "FULL_RAW_GAP_RECOVERY"))
    parser.add_argument("--apply", action="store_true", help="Write to archive only if its exclusive lock is free")
    args = parser.parse_args()
    report = reconcile(args.archive, args.recovery, args.apply)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
