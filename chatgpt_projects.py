# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Acquire ChatGPT Project records through the authenticated web-backend adapter."""
import hashlib
import json
import urllib.parse
from pathlib import Path

from backup_runtime import atomic_json, file_hash, legacy


def _unwrap_project(record):
    if not isinstance(record, dict):
        return None, []
    first = record.get("gizmo") or record
    if not isinstance(first, dict):
        return None, []
    inner = first.get("gizmo") or first
    if not isinstance(inner, dict):
        return None, []
    attachments = first.get("files") or inner.get("files") or record.get("files") or []
    return inner, attachments if isinstance(attachments, list) else []


def collect_project_index(runtime):
    """Save each available project and its conversation listing incrementally."""
    base = Path(runtime.out_dir) / "projects"
    base.mkdir(parents=True, exist_ok=True)
    projects = []
    by_id = {}
    cursor = None
    seen_cursors = set()
    listing_complete = False
    runtime.emit("projects_index_start")
    for page in range(200):
        runtime.gate()
        params = {"owned_only": "true", "conversations_per_gizmo": "0"}
        if cursor is not None:
            params["cursor"] = cursor
        response = runtime.request("/gizmos/snorlax/sidebar", params, max_retries=2)
        if not isinstance(response, dict) or not isinstance(response.get("items"), list):
            runtime.emit("projects_index_unavailable", page=page + 1)
            break
        records = response["items"]
        for item in records:
            gizmo, files = _unwrap_project(item)
            if not gizmo or not gizmo.get("id"):
                continue
            project_id = str(gizmo["id"])
            name = (gizmo.get("display") or {}).get("name") or gizmo.get("name") or "Untitled Project"
            folder_name = legacy.sanitize(name, 55) + "_" + legacy.sanitize(project_id, 60)
            folder = base / folder_name
            folder.mkdir(parents=True, exist_ok=True)
            existing = by_id.get(project_id)
            if existing is not None:
                continue
            entry = {"id": project_id, "name": name, "folder": folder_name,
                     "files": files, "conversations": [], "index_complete": False}
            by_id[project_id] = entry
            projects.append(entry)
            atomic_json(folder / "project_raw.json", item)
            (folder / "instructions.md").write_text(
                "# " + name + "\n\n" + str(gizmo.get("instructions") or ""), encoding="utf-8")
            runtime.emit("project_saved", project_id=project_id, files=len(files))
        atomic_json(base / "project-index.json", {"projects": projects,
                                                     "sidebar_complete": False})
        cursor_next = response.get("cursor")
        if not cursor_next:
            listing_complete = True
            break
        if str(cursor_next) in seen_cursors:
            runtime.emit("project_cursor_cycle", page=page + 1)
            break
        seen_cursors.add(str(cursor_next))
        cursor = str(cursor_next)

    all_conversations = {}
    for entry in projects:
        runtime.gate()
        project_id = entry["id"]
        folder = base / entry["folder"]
        cursor = "0"
        cursors = set()
        indexed = {}
        for page in range(500):
            runtime.gate()
            response = runtime.request(
                "/gizmos/" + urllib.parse.quote(project_id, safe="") + "/conversations",
                {"cursor": cursor}, max_retries=2)
            if not isinstance(response, dict) or not isinstance(response.get("items"), list):
                runtime.emit("project_conversations_unavailable",
                             project_id=project_id, page=page + 1)
                break
            for conversation in response["items"]:
                if not isinstance(conversation, dict) or not conversation.get("id"):
                    continue
                cid = str(conversation["id"])
                indexed[cid] = conversation
                all_conversations[cid] = conversation
            entry["conversations"] = list(indexed)
            atomic_json(folder / "conversations_index.json",
                        {"project_id": project_id, "items": list(indexed.values()),
                         "index_complete": False})
            next_cursor = response.get("cursor")
            if not next_cursor:
                entry["index_complete"] = True
                break
            if str(next_cursor) in cursors:
                runtime.emit("project_conversation_cursor_cycle", project_id=project_id)
                break
            cursors.add(str(next_cursor))
            cursor = str(next_cursor)
        atomic_json(folder / "conversations_index.json",
                    {"project_id": project_id, "items": list(indexed.values()),
                     "index_complete": entry["index_complete"]})
        atomic_json(base / "project-index.json",
                    {"projects": projects, "sidebar_complete": listing_complete})
        runtime.emit("project_conversations_indexed",
                     project_id=project_id, count=len(indexed),
                     complete=entry["index_complete"])
    atomic_json(base / "project-index.json",
                {"projects": projects, "sidebar_complete": listing_complete})
    runtime.emit("projects_index_complete", projects=len(projects),
                 conversations=len(all_conversations),
                 complete=listing_complete and all(p["index_complete"] for p in projects))
    return list(all_conversations.values()), projects


def download_project_files(runtime, projects):
    base = Path(runtime.out_dir) / "projects"
    total_ok = 0
    total_missing = 0
    total_excluded = 0
    runtime._current_conversation_id = None
    runtime._asset_origin = "project_file"
    for project in projects:
        runtime.gate()
        runtime._current_project_id = project["id"]
        folder = base / project["folder"]
        asset_dir = folder / "files"
        manifest = []
        for metadata in project.get("files") or []:
            if not isinstance(metadata, dict):
                continue
            fid = metadata.get("file_id") or metadata.get("id")
            if not fid:
                continue
            fid = str(fid)
            name = str(metadata.get("name") or "Project file")
            mime = str(metadata.get("type") or metadata.get("mime_type") or "")
            cat, ext = legacy.resolve_category_and_ext(mime, name)
            filename = legacy.sanitize(Path(name).stem, 55) + "_" + hashlib.sha256(fid.encode()).hexdigest()[:12] + "." + ext
            target = asset_dir / filename
            from backup_runtime import valid_binary
            cached = valid_binary(target, mime)
            excluded = not cached and not getattr(runtime, "wants_file", lambda *_: True)(name, mime)
            ok = cached if excluded else runtime.download_binary(fid, str(target), mime=mime)
            entry = {"file_id": fid, "original_name": name, "filename": filename,
                     "mime": mime,
                     "status": "excluded_by_user" if excluded else "ok" if ok else "missing"}
            if str(target) in runtime._download_provenance:
                entry["source_original"] = runtime._download_provenance[str(target)]
            if ok:
                entry["sha256"] = file_hash(target)
                total_ok += 1
            elif excluded:
                entry["excluded_reason"] = "File extension deselected by user"
                total_excluded += 1
            else:
                total_missing += 1
            manifest.append(entry)
            atomic_json(folder / "files_manifest.json", manifest)
        if not manifest:
            atomic_json(folder / "files_manifest.json", manifest)
    runtime.emit("project_files_checked", downloaded=total_ok, unavailable=total_missing,
                 excluded=total_excluded)
    return {"downloaded": total_ok, "missing": total_missing, "excluded": total_excluded}
