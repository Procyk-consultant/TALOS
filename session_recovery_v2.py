# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Faithful *accessible* message and file-reference rendering, separate from binary acquisition.

ROLE: Preserve available conversation messages, tool outputs and downloadable file references.
Input: existing immutable raw_dag.json, assets_manifest.json.
Output: staged readable transcripts, tool log and evidence-based artifact ledger.
"""
import collections
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "chatgpt_full_archive" / "conversations"
IDS = ()
SANDBOX = re.compile(r"sandbox:/mnt/data/[^\s)\]\"<>]+")
SECRETS = re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s]+")
CONTROL = re.compile(r"[\x00-\x1f]+")
RECAP_TYPES = {"reasoning_recap"}
PRIVATE_TYPES = {"thoughts"}
def clean_text(value):
    return SECRETS.sub(r"\1[REDACTED]", str(value))
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(128*1024),b""):
            h.update(block)
    return h.hexdigest()
def ordered_messages(data):
    mapping=data.get("mapping") or {}
    cur=data.get("current_node")
    path=[]
    used=set()
    while cur in mapping and cur not in used:
        used.add(cur)
        node=mapping[cur]
        if isinstance(node,dict) and isinstance(node.get("message"),dict):
            path.insert(0,node["message"])
        cur=node.get("parent") if isinstance(node,dict) else None
    for node in mapping.values():
        if not isinstance(node,dict) or not isinstance(node.get("message"),dict):continue
        msg=node["message"]
        if msg.get("id") not in {x.get("id") for x in path}:
            path.append(msg)
    return path
def artifact_name(link):
    remainder=unquote(link.replace("sandbox:/mnt/data/","",1)).replace("\\","/")
    pieces=PurePosixPath(remainder).parts
    if not pieces or any(part in (".","..") for part in pieces) or remainder.startswith("/"):
        return None
    return str(PurePosixPath(*pieces))
def render_message(message):
    who=message.get("author") or {}
    content=message.get("content") or {}
    meta=message.get("metadata") or {}
    if not isinstance(content,dict):content={}
    if not isinstance(meta,dict):meta={}
    role=str(who.get("role") or "unknown").upper()
    name=str(who.get("name") or "")
    kind=str(content.get("content_type") or "unknown")
    label=f"### [{role}"+(f": {name}" if name else "")+f"] | {kind}"
    flags=[]
    for key in ("model_slug","recipient","message_type","tool_summary_type","reasoning_status",
                "invoked_plugin","invoked_resource","tool_invoking_message","tool_invoked_message"):
        val=meta.get(key) if key!="recipient" else message.get(key)
        if val is not None and val != "":
            flags.append(f"{key}={clean_text(json.dumps(val,ensure_ascii=False,default=str))[:1200]}")
    lines=[label]
    if flags:lines.append("Metadata: "+ " | ".join(flags))
    if kind in PRIVATE_TYPES:
        lines.append("*Internal reasoning content is not reproduced. See public reasoning recap when available.*")
        return "\n\n".join(lines)
    parts=content.get("parts") or []
    text=content.get("text")
    blocks=[p for p in parts if isinstance(p,str)]
    dict_parts=[p for p in parts if isinstance(p,dict)]
    for p in blocks:
        lines.append(clean_text(p))
    if isinstance(text,str) and text and text not in blocks:
        language=str(content.get("language") or "text")
        if kind=="code":
            lines.append("#### Tool/code input\n\n```"+language+"\n"+clean_text(text)+"\n```")
        elif kind=="execution_output":
            lines.append("#### Tool execution output\n\n```text\n"+clean_text(text)+"\n```")
        elif kind in RECAP_TYPES:
            lines.append("#### Available reasoning summary\n\n"+clean_text(text))
        else:
            lines.append(clean_text(text))
    for p in dict_parts:
        if p.get("content_type")=="image_asset_pointer":
            lines.append("Image reference: `"+str(p.get("asset_pointer") or "(no pointer)")+"`")
        else:
            lines.append("#### Structured content\n\n```json\n"+
                         clean_text(json.dumps(p,ensure_ascii=False,indent=2,default=str))+"\n```")
    if len(lines)<=2:
        lines.append("*(No public text payload in this message representation.)*")
    lines.append("---")
    return "\n\n".join(lines)
def build_one(cid, output, target_override=None, source_root=None):
    root=Path(source_root) if source_root is not None else ARCHIVE
    folder=next(p for p in root.iterdir() if p.is_dir() and p.name.endswith(cid))
    raw=folder/"raw_dag.json"
    raw_bytes=raw.read_bytes()
    data=json.loads(raw_bytes)
    if not isinstance(data.get("mapping"),dict):
        raise ValueError("Missing original mapping")
    manifest=json.loads((folder/"assets_manifest.json").read_text(encoding="utf-8"))
    messages=ordered_messages(data)
    target=Path(target_override) if target_override is not None else Path(output)/cid
    target.mkdir(parents=True,exist_ok=True)
    artifact_links={}
    for message in messages:
        content=message.get("content") or {}
        if not isinstance(content,dict):continue
        values=[]
        if isinstance(content.get("text"),str):values.append(content["text"])
        for p in content.get("parts") or []:
            if isinstance(p,str):values.append(p)
        for text in values:
            for link in SANDBOX.findall(text):
                link=link.rstrip(".,;")
                relative=artifact_name(link)
                if relative and link not in artifact_links:
                    artifact_links[link]={"source_url":link,"relative_path":relative,
                                          "status":"referenced_not_downloaded",
                                          "source":"original_conversation_text"}
    saved=0
    for fid,item in (manifest.get("assets") or {}).items():
        if not isinstance(item,dict):continue
        if item.get("status")=="ok":saved+=1
    docs=["# "+str(data.get("title") or cid),
          "Conversation ID: "+cid,
          "Source raw DAG SHA-256: "+hashlib.sha256(raw_bytes).hexdigest(),
          "Messages: "+str(len(messages)),
          "All branches are represented after the active path. Public tool call and output text is included.",
          "Private internal reasoning is not reproduced.",
          "---"]
    trace=[]
    for ix,message in enumerate(messages,1):
        rendered=render_message(message)
        docs.append(rendered)
        who=message.get("author") or {}
        if who.get("role")=="tool" or (message.get("content") or {}).get("content_type") in ("code","execution_output"):
            trace.append(rendered)
    (target/"transcript_full.md").write_text("\n\n".join(docs),encoding="utf-8")
    (target/"tool_activity.md").write_text("# Tool activity for "+cid+"\n\n"+"\n\n".join(trace),encoding="utf-8")
    entries=list(artifact_links.values())
    earlier=target/"generated_artifacts_manifest.json"
    if earlier.is_file():
        try:
            previous=json.loads(earlier.read_text(encoding="utf-8"))
            previous_by_url={e.get("source_url"):e for e in previous.get("generated_artifacts") or []
                             if isinstance(e,dict) and e.get("source_url")}
            for entry in entries:
                old=previous_by_url.get(entry["source_url"])
                if not old or old.get("status") not in (
                        "local_candidate_copied_origin_unverified",
                        "verified_original_library_sha256"):
                    continue
                stored=old.get("copied_relative_path") or ""
                dest=(target/stored).resolve()
                if (dest.is_file() and dest.is_relative_to(target.resolve())
                        and old.get("sha256")==sha(dest)):
                    entry.update({k:old[k] for k in
                                  ("status","source_class","copied_relative_path","bytes","sha256",
                                   "library_file_id","source_file_id") if k in old})
        except (ValueError,OSError,TypeError):
            pass
    ledger={"conversation_id":cid,"source_raw_sha256":sha(raw),
            "generated_artifacts":entries,
            "artifacts_linked":len(entries),
            "artifacts_binary_verified":sum(
                e.get("status")=="verified_original_library_sha256" for e in entries),
            "original_attachment_manifest":str(folder/"assets_manifest.json"),
            "original_uploaded_assets_saved":saved,
            "original_uploaded_assets_missing":sum(isinstance(v,dict) and v.get("status") not in ("ok", "excluded_by_user")
                                                   for v in (manifest.get("assets") or {}).values())}
    (target/"generated_artifacts_manifest.json").write_text(
        json.dumps(ledger,ensure_ascii=False,indent=2),encoding="utf-8")
    return {"title":data.get("title"),"session":cid,
            "source_nodes":len(data["mapping"]),"messages_rendered":len(messages),
            "tool_entries_rendered":len(trace),"generated_artifact_links":len(entries),
            "binary_artifacts_recovered":ledger["artifacts_binary_verified"],
            "transcript_bytes":(target/"transcript_full.md").stat().st_size,
            "saved_uploads":saved,
            "missing_uploads":ledger["original_uploaded_assets_missing"]}
def main():
    out=ROOT/"TEST_REPAIR_3_SESSIONS"/"repaired"
    result=[build_one(cid,out) for cid in IDS]
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":
    main()
