# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Extract directly evidenced project/GPT/plugin/skill associations from local raw data."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from backup_runtime import atomic_json


def build_local_inventory(archive, emit=None, gate=None):
    root = Path(archive)
    out = root / "inventory"
    out.mkdir(parents=True, exist_ok=True)
    conversations = []
    plugins = Counter()
    gizmos = defaultdict(list)
    project_candidates = defaultdict(list)
    skill_references = Counter()
    parse_failed = []
    files = sorted((root / "conversations").glob("*/raw_dag.json"))
    for ix, raw_path in enumerate(files, 1):
        if gate:
            gate()
        try:
            raw_text = raw_path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
        except (OSError, UnicodeError, ValueError):
            parse_failed.append(raw_path.parent.name)
            continue
        cid = data.get("conversation_id") or data.get("id") or raw_path.parent.name
        plugin_ids = [str(v) for v in (data.get("plugin_ids") or []) if v]
        for plug in set(plugin_ids):
            plugins[plug] += 1
        gid = data.get("gizmo_id")
        gtype = data.get("gizmo_type")
        if gid:
            gizmos[str(gid)].append(str(cid))
            if str(gid).startswith("g-p-") or "project" in str(gtype or "").lower():
                project_candidates[str(gid)].append(str(cid))
        record = {"conversation_id": str(cid), "title": data.get("title") or "",
                  "update_time": data.get("update_time"), "gizmo_id": gid,
                  "gizmo_type": gtype, "plugin_ids": plugin_ids,
                  "conversation_template_id": data.get("conversation_template_id"),
                  "context_scopes": data.get("context_scopes") or []}
        conversations.append(record)
        for skill in set(re.findall(r"skills://[A-Za-z0-9_./-]+", raw_text)):
            skill_references[skill] += 1
        if emit and ix % 100 == 0:
            emit("inventory_progress", scanned=ix, total=len(files))
    report = {
        "source": "conversation raw_dag.json only",
        "limitations": "Associations and textual references are not a full project, plugin or skill configuration export.",
        "conversations_indexed": len(conversations),
        "conversation_files_unreadable": parse_failed,
        "plugin_ids_referenced": dict(plugins),
        "gizmo_conversation_groups": dict(gizmos),
        "explicit_project_type_candidates": dict(project_candidates),
        "skills_uris_referenced": dict(skill_references),
        "conversations": conversations
    }
    atomic_json(out / "chatgpt_associations.json", report)
    if emit:
        emit("inventory_complete", conversations=len(conversations),
             plugins=len(plugins), gizmo_groups=len(gizmos),
             explicit_project_candidates=len(project_candidates),
             skills=len(skill_references), unreadable=len(parse_failed))
    return {"conversations": len(conversations), "plugin_ids": len(plugins),
            "gizmo_groups": len(gizmos), "project_candidates": len(project_candidates),
            "skills": len(skill_references), "unreadable": len(parse_failed)}
