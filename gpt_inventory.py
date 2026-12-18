# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Loss-aware preservation of the current nested custom GPT inventory schema."""
import hashlib
import json
import time
from pathlib import Path

from backup_runtime import atomic_json, legacy, valid_binary, file_hash


def _gpt_records(response):
    """Return deduplicated GPT resources and their inventory cut provenance."""
    records = {}
    cut_cursors = {}
    if isinstance(response.get("cuts"), list):
        for cut in response["cuts"]:
            if not isinstance(cut, dict):
                continue
            cut_id = str((cut.get("info") or {}).get("id") or "unknown")
            listing = cut.get("list") or {}
            if not isinstance(listing, dict):
                continue
            cut_cursors[cut_id] = bool(listing.get("cursor"))
            for wrapper in listing.get("items") or []:
                if not isinstance(wrapper, dict):
                    continue
                resource = wrapper.get("resource") or {}
                gizmo = resource.get("gizmo") if isinstance(resource, dict) else None
                if not isinstance(gizmo, dict) or not gizmo.get("id"):
                    continue
                gid = str(gizmo["id"])
                if gid not in records:
                    records[gid] = {"resource": resource, "cuts": [cut_id]}
                elif cut_id not in records[gid]["cuts"]:
                    records[gid]["cuts"].append(cut_id)
    for legacy_row in response.get("gizmos") or []:
        if not isinstance(legacy_row, dict):
            continue
        gizmo = legacy_row.get("gizmo") or legacy_row
        if isinstance(gizmo, dict) and gizmo.get("id"):
            gid = str(gizmo["id"])
            records.setdefault(gid, {"resource": legacy_row, "cuts": ["legacy"]})
    return records, cut_cursors


def preserve_gpts_from_response(response, output_root, event=None):
    """Save full resource metadata, human-readable instructions and a file status ledger.

    The API uses opaque paging cursors; do not claim inventory completeness while
    cursors remain and a verified pagination contract is unavailable.
    """
    if not isinstance(response, dict):
        raise ValueError("Custom GPT listing must be a JSON object.")
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    atomic_json(root / "gpt_listing_raw.json", response)
    seen, cut_cursors = _gpt_records(response)
    reports = []
    total_files = 0
    missing_files = 0
    for gid, details in seen.items():
        resource = details["resource"]
        gizmo = resource.get("gizmo") or resource
        if not isinstance(gizmo, dict):
            continue
        name = str((gizmo.get("display") or {}).get("name") or "Custom GPT")
        directory = root / (legacy.sanitize(name, 60) + "_" + legacy.sanitize(gid, 60))
        directory.mkdir(parents=True, exist_ok=True)
        atomic_json(directory / "resource.json", resource)
        (directory / "instructions.md").write_text(
            "# " + name + "\n\n" + str(gizmo.get("instructions") or "") + "\n",
            encoding="utf-8")
        knowledge = []
        for record in resource.get("files") or []:
            if not isinstance(record, dict):
                continue
            fid = record.get("file_id") or record.get("id")
            if not fid:
                continue
            fid = str(fid)
            name_source = str(record.get("name") or "GPT knowledge file")
            mime = str(record.get("type") or record.get("mime_type") or "")
            _, ext = legacy.resolve_category_and_ext(mime, name_source)
            filename = (legacy.sanitize(Path(name_source).stem, 50) + "_" +
                        hashlib.sha256(fid.encode()).hexdigest()[:12] + "." + ext)
            destination = directory / "files" / filename
            exists = valid_binary(destination, mime)
            row = {"source_file_id": fid, "original_name": name_source,
                   "mime_type": mime, "filename": filename,
                   "status": "downloaded" if exists else "missing",
                   "reason": None if exists else "No verified GPT knowledge-file download method",
                   "source_metadata": record}
            if exists:
                row["sha256"] = file_hash(destination)
            else:
                missing_files += 1
            knowledge.append(row)
            total_files += 1
        atomic_json(directory / "knowledge_manifest.json",
                    {"gpt_id": gid, "files": knowledge, "all_files_saved": bool(knowledge) and
                     all(x["status"] == "downloaded" for x in knowledge)})
        reports.append({"gpt_id": gid, "name": name, "folder": directory.name,
                        "inventory_cuts": details["cuts"],
                        "knowledge_files": len(knowledge),
                        "knowledge_missing": sum(x["status"] != "downloaded" for x in knowledge),
                        "metadata_saved": True})
        if event:
            event("gpt_metadata_saved", gpt_id=gid, knowledge_files=len(knowledge))
    result = {"unique_gpts": len(reports), "knowledge_refs": total_files,
              "missing_knowledge": missing_files, "cuts_with_cursor": cut_cursors,
              "listing_complete": bool(cut_cursors) and not any(cut_cursors.values()),
              "status": "partial" if any(cut_cursors.values()) or missing_files else "metadata_preserved",
              "records": reports}
    atomic_json(root / "gpt_index.json", result)
    if event:
        event("gpt_inventory_checkpointed", unique_gpts=len(reports),
              knowledge_refs=total_files, missing_knowledge=missing_files,
              listing_complete=result["listing_complete"])
    return {k: v for k, v in result.items() if k != "records"}


def download_gpt_knowledge(runtime, output_root, max_files=None, delay=0.35):
    """Download GPT-owned knowledge files with source integrity and atomic checkpoints."""
    root = Path(output_root)
    index_path = root / "gpt_index.json"
    if not index_path.is_file():
        raise FileNotFoundError("GPT inventory must be saved before downloading files")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    attempted = 0
    downloaded = 0
    already_saved = 0
    unavailable = 0
    excluded_count = 0
    for record in index.get("records") or []:
        runtime.gate()
        gid = str(record["gpt_id"])
        folder = root / record["folder"]
        manifest_path = folder / "knowledge_manifest.json"
        if not manifest_path.is_file():
            continue
        ledger = json.loads(manifest_path.read_text(encoding="utf-8"))
        runtime._current_project_id = gid
        runtime._current_conversation_id = None
        runtime._asset_origin = "project_file"
        for entry in ledger.get("files") or []:
            runtime.gate()
            if max_files is not None and attempted >= max_files:
                break
            dest = folder / "files" / entry["filename"]
            mime = entry.get("mime_type") or ""
            is_excluded = (not valid_binary(dest, mime) and
                           not getattr(runtime, "wants_file", lambda *_: True)(
                               entry.get("original_name") or entry["filename"], mime))
            if is_excluded:
                excluded_count += 1
                entry["status"] = "excluded_by_user"
                entry["reason"] = "File extension deselected by user"
                ledger["all_files_saved"] = False
                atomic_json(manifest_path, ledger)
                continue
            if valid_binary(dest, mime):
                already_saved += 1
                success = True
            else:
                attempted += 1
                success = runtime.download_binary(
                    entry["source_file_id"], str(dest), max_retries=1, mime=mime)
                if success:
                    downloaded += 1
                else:
                    unavailable += 1
                if delay > 0:
                    time.sleep(delay)
            if success:
                entry["status"] = "downloaded"
                entry["reason"] = None
                entry["sha256"] = file_hash(dest)
                source_info = runtime._download_provenance.get(str(dest))
                if source_info:
                    entry["source_original"] = source_info
            else:
                entry["status"] = "missing"
                entry["reason"] = "Download URL unavailable or binary failed validation"
            ledger["all_files_saved"] = bool(ledger.get("files")) and all(
                item.get("status") == "downloaded" for item in ledger["files"])
            atomic_json(manifest_path, ledger)
            runtime.emit("gpt_file_checkpoint", gpt_id=gid, success=success,
                         attempted=attempted, downloaded=downloaded,
                         unavailable=unavailable)
        record["knowledge_missing"] = sum(
            item.get("status") not in ("downloaded", "excluded_by_user")
            for item in ledger.get("files") or [])
        record["knowledge_excluded"] = sum(
            item.get("status") == "excluded_by_user" for item in ledger.get("files") or [])
        if max_files is not None and attempted >= max_files:
            break
    index["missing_knowledge"] = sum(
        item.get("knowledge_missing", item.get("knowledge_files", 0))
        for item in index.get("records") or [])
    index["excluded_knowledge"] = sum(
        item.get("knowledge_excluded", 0) for item in index.get("records") or [])
    index["status"] = "partial" if index["missing_knowledge"] or not index.get(
        "listing_complete") else "complete"
    atomic_json(index_path, index)
    result = {"attempted": attempted, "downloaded": downloaded,
              "already_saved": already_saved, "unavailable": unavailable,
              "excluded": excluded_count,
              "total_known_refs": index.get("knowledge_refs"),
              "remaining_known_missing": index["missing_knowledge"],
              "remaining_known_excluded": index["excluded_knowledge"],
              "listing_complete": bool(index.get("listing_complete"))}
    runtime.emit("gpt_files_checked", **result)
    return result


def collect_custom_gpts(runtime):
    runtime.gate()
    source = runtime.request("/gizmos/mine", {"limit": 100}, max_retries=2)
    if not isinstance(source, dict):
        runtime.emit("gpt_listing_unavailable")
        return {"status": "listing_unavailable", "unique_gpts": 0}
    inventory = preserve_gpts_from_response(source, runtime.agent_root, runtime.emit)
    downloads = download_gpt_knowledge(runtime, runtime.agent_root)
    return {"inventory": inventory, "files": downloads}
