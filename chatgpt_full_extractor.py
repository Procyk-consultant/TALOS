#!/usr/bin/env python3
# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
import os
import sys

print("\n" + "="*60)
print("[+] ChatGPT Full-Fidelity Extractor Initializing...")
print("="*60)

import json
import time
import re
import base64
import random
import urllib.request
import urllib.error
from datetime import datetime

BACKEND_URL = "https://chatgpt.com/backend-api"

EXT_MAP = {
    'python': 'py', 'py': 'py', 'javascript': 'js', 'js': 'js',
    'typescript': 'ts', 'ts': 'ts', 'html': 'html', 'css': 'css',
    'json': 'json', 'yaml': 'yaml', 'yml': 'yml', 'markdown': 'md',
    'md': 'md', 'bash': 'sh', 'sh': 'sh', 'shell': 'sh',
    'powershell': 'ps1', 'ps1': 'ps1', 'sql': 'sql', 'rust': 'rs',
    'go': 'go', 'c': 'c', 'cpp': 'cpp', 'csharp': 'cs', 'cs': 'cs'
}

MIME_CATEGORIES = {
    'image/jpeg': ('images', 'jpg'),
    'image/png': ('images', 'png'),
    'image/webp': ('images', 'webp'),
    'image/gif': ('images', 'gif'),
    'image/svg+xml': ('images', 'svg'),
    'image/bmp': ('images', 'bmp'),
    'application/pdf': ('documents', 'pdf'),
    'text/plain': ('documents', 'txt'),
    'text/markdown': ('documents', 'md'),
    'text/csv': ('documents', 'csv'),
    'application/msword': ('documents', 'doc'),
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ('documents', 'docx'),
    'application/vnd.ms-excel': ('documents', 'xls'),
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ('documents', 'xlsx'),
    'application/zip': ('artifacts', 'zip'),
    'application/x-tar': ('artifacts', 'tar'),
    'application/gzip': ('artifacts', 'gz'),
    'application/x-7z-compressed': ('artifacts', '7z'),
    'application/json': ('artifacts', 'json')
}

def clean_input_token(raw_val):
    if not raw_val:
        return ""
    match = re.search(r'eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+', raw_val)
    if match:
        return match.group(0)
    return raw_val.strip().strip('"').strip("'")

def extract_account_id_from_jwt(jwt_token):
    try:
        payload_b64 = jwt_token.split('.')[1]
        payload_b64 += '=' * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode('utf-8')).decode('utf-8'))
        return payload.get("https://api.openai.com/auth", {}).get("chatgpt_account_id")
    except Exception:
        return None

def parse_timestamp(val):
    if not val:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(val)
    except (ValueError, TypeError):
        pass
    try:
        return datetime.fromisoformat(str(val).replace('Z', '+00:00')).timestamp()
    except Exception:
        return 0.0

def sanitize(name, max_len=60):
    if not name:
        return "untitled"
    clean = re.sub(r'[\\/*?:"<>|]', "_", str(name)).strip()
    return clean[:max_len] if clean else "untitled"

def resolve_category_and_ext(mime_type="", filename=""):
    mime = (mime_type or "").lower().strip()
    ext = os.path.splitext(filename)[1].lower().strip(".") if filename else ""

    if mime in MIME_CATEGORIES:
        return MIME_CATEGORIES[mime][0], MIME_CATEGORIES[mime][1]
    if mime.startswith("image/") or ext in ['jpg', 'jpeg', 'png', 'webp', 'gif', 'svg', 'bmp']:
        return "images", ext or "png"
    if ext in ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'txt', 'csv', 'md', 'rtf', 'odt']:
        return "documents", ext or "bin"
    if ext in ['zip', 'tar', 'gz', '7z', 'rar', 'json', 'parquet', 'feather']:
        return "artifacts", ext or "bin"
    return "artifacts", ext or "bin"


class FullFidelityExtractor:
    def __init__(self, token, account_id=None, out_dir="chatgpt_full_archive"):
        self.token = token.strip()
        self.account_id = account_id.strip() if account_id else None
        self.out_dir = out_dir

        self.conv_root = os.path.join(out_dir, "conversations")
        self.agent_root = os.path.join(out_dir, "agents_and_gpts")
        self.state_file = os.path.join(out_dir, "state.json")

        os.makedirs(self.conv_root, exist_ok=True)
        os.makedirs(self.agent_root, exist_ok=True)

        self.existing_disk_folders = self.index_disk_folders()
        self.state = self.load_and_migrate_state()

    def index_disk_folders(self):
        mapping = {}
        if not os.path.exists(self.conv_root):
            return mapping

        for entry in os.scandir(self.conv_root):
            if entry.is_dir():
                raw_dag = os.path.join(entry.path, "raw_dag.json")
                if os.path.exists(raw_dag):
                    try:
                        with open(raw_dag, "r", encoding="utf-8") as f:
                            data = json.load(f)
                            cid = data.get("conversation_id") or data.get("id")
                            if cid:
                                mapping[cid] = entry.path
                                continue
                    except Exception:
                        pass
                parts = entry.name.split("_")
                for p in parts:
                    if len(p) >= 32:
                        mapping[p] = entry.path
        return mapping

    def load_and_migrate_state(self):
        state = {"conversations": {}, "completed_agents": []}
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)

                if "completed_conversations" in raw and isinstance(raw["completed_conversations"], list):
                    for cid in raw["completed_conversations"]:
                        state["conversations"][cid] = {
                            "updated_at": 0.0,
                            "files_extracted": False,
                            "downloaded_files": []
                        }
                elif "conversations" in raw:
                    state["conversations"] = raw["conversations"]

                state["completed_agents"] = raw.get("completed_agents", [])
            except Exception as e:
                print(f"[!] Warning reading state.json: {e}")
        return state

    def save_state(self):
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)

    def request(self, endpoint, params=None, max_retries=8):
        url = f"{BACKEND_URL}{endpoint}"
        if params:
            query_str = "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{url}?{query_str}"

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        }
        if self.account_id:
            headers["ChatGPT-Account-Id"] = self.account_id

        for attempt in range(1, max_retries + 1):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=60) as resp:
                    if resp.status == 200:
                        return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                retry_after = e.headers.get("Retry-After")
                wait_time = int(retry_after) if retry_after else (attempt * 8 + random.uniform(1, 4))

                if e.code == 429:
                    print(f"  [!] HTTP 429 (Rate Limit). Backing off for {wait_time:.1f}s (Attempt {attempt}/{max_retries})...")
                    time.sleep(wait_time)
                elif e.code in (500, 502, 503, 504):
                    print(f"  [!] Server error {e.code}. Retrying in {wait_time:.1f}s...")
                    time.sleep(wait_time)
                elif e.code == 401:
                    print("\n[FATAL] HTTP 401 Unauthorized. Access token expired.")
                    print("Open https://chatgpt.com/api/auth/session in Chrome to get your fresh token.")
                    raise SystemExit(1)
                elif e.code == 404:
                    return None
                else:
                    if attempt == max_retries:
                        return None
                    time.sleep(3)
            except Exception:
                time.sleep(attempt * 3)
        return None

    def fetch_all_conversations(self):
        print("\n=== Phase 1: Dynamic Indexing of All Conversations ===")
        conversations = []
        offset = 0
        limit = 50

        while True:
            data = self.request("/conversations", {"offset": offset, "limit": limit, "order": "updated"})
            if not data or "items" not in data:
                break

            items = data["items"]
            if not items:
                break

            conversations.extend(items)
            print(f"[*] Indexed {len(conversations)} conversations...")

            if len(items) < limit or data.get("has_missing_data") is False:
                break

            offset += len(items)
            time.sleep(0.2)

        print(f"[✓] Completed Indexing: Found {len(conversations)} total conversations.")
        return conversations

    def get_download_url(self, file_id):
        res = self.request(f"/files/download/{file_id}?inline=false")
        if res:
            return res.get("download_url") or res.get("url")
        return None

    def download_binary(self, file_id, target_path, max_retries=4):
        if os.path.exists(target_path) and os.path.getsize(target_path) > 0:
            return True

        download_url = self.get_download_url(file_id)
        if not download_url:
            return False

        for attempt in range(1, max_retries + 1):
            try:
                req = urllib.request.Request(download_url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                })
                with urllib.request.urlopen(req, timeout=90) as resp:
                    if resp.status == 200:
                        with open(target_path, "wb") as f:
                            while chunk := resp.read(65536):
                                f.write(chunk)
                        return True
            except Exception:
                time.sleep(attempt * 3)
        return False

    def traverse_dag(self, conv_data):
        mapping = conv_data.get("mapping", {})
        if not mapping:
            return []

        active_path = []
        visited = set()
        curr = conv_data.get("current_node")

        while curr and curr in mapping and curr not in visited:
            visited.add(curr)
            node = mapping[curr]
            if node.get("message"):
                active_path.insert(0, node["message"])
            curr = node.get("parent")

        active_ids = {m["id"] for m in active_path if "id" in m}
        all_messages = list(active_path)

        for nid, node in mapping.items():
            if nid not in visited and node.get("message"):
                msg = node["message"]
                if msg.get("id") not in active_ids:
                    all_messages.append(msg)

        return all_messages

    def extract_assets_for_node(self, msg, cat_dirs, downloaded_registry):
        metadata = msg.get("metadata", {})
        content = msg.get("content", {})
        parts = content.get("parts", []) if isinstance(content, dict) else []
        file_map = {}

        # 1. User Uploads
        for att in metadata.get("attachments", []):
            fid = att.get("id")
            fname = att.get("name")
            mime = att.get("mime_type", "")
            if not fid:
                continue

            category, ext = resolve_category_and_ext(mime, fname or "")
            clean_name = sanitize(fname) if fname else f"{fid}.{ext}"
            target_path = os.path.join(cat_dirs[category], clean_name)

            if fid not in downloaded_registry:
                if self.download_binary(fid, target_path):
                    downloaded_registry.append(fid)
                    print(f"    [+] Saved original {category}: {clean_name}")
                    time.sleep(0.15)

            file_map[fid] = (category, clean_name)

        # 2. AI Generated Images
        for part in parts:
            if isinstance(part, dict) and part.get("content_type") == "image_asset_pointer":
                pointer = part.get("asset_pointer", "")
                mime = part.get("mime_type", "image/png")
                fid = pointer.replace("sediment://", "").strip()
                if not fid:
                    continue

                category, ext = resolve_category_and_ext(mime, "")
                part_meta = part.get("metadata") or {}
                dalle_meta = part_meta.get("dalle") or {}
                gen_title = metadata.get("image_gen_title") or dalle_meta.get("gen_id")
                clean_name = f"{sanitize(gen_title)}.{ext}" if gen_title else f"gen_{fid[:16]}.{ext}"
                target_path = os.path.join(cat_dirs[category], clean_name)

                if fid not in downloaded_registry:
                    if self.download_binary(fid, target_path):
                        downloaded_registry.append(fid)
                        print(f"    [+] Saved original {category}: {clean_name}")
                        time.sleep(0.15)

                file_map[fid] = (category, clean_name)

        return file_map

    def extract_message_payload(self, msg, code_dir, cat_dirs, snippet_counter, file_map):
        author = msg.get("author", {})
        role = author.get("role", "unknown").upper()
        name = author.get("name", "")
        metadata = msg.get("metadata", {})
        model = metadata.get("model_slug", "")
        time_epoch = parse_timestamp(msg.get("create_time"))
        msg_time = datetime.fromtimestamp(time_epoch).strftime("%Y-%m-%d %H:%M:%S") if time_epoch else ""

        md_section = [f"### [{role}" + (f": {name}" if name else "") + f"]" + (f" *(Model: {model})*" if model else "") + (f" *({msg_time})*" if msg_time else "")]

        thoughts = metadata.get("thoughts") or metadata.get("thought") or msg.get("thought")
        if thoughts:
            md_section.append("#### <thought>\n" + str(thoughts).strip() + "\n</thought>\n")

        citations = metadata.get("citations", [])
        if citations:
            md_section.append("**Cited Sources:**")
            for c in citations:
                c_meta = c.get("metadata", {})
                c_url = c_meta.get("url", "")
                c_title = c_meta.get("title", c_url)
                if c_url:
                    md_section.append(f"- [{c_title}]({c_url})")
            md_section.append("")

        content = msg.get("content", {})
        parts = content.get("parts", []) if isinstance(content, dict) else []

        for part in parts:
            if isinstance(part, str):
                md_section.append(part)
                matches = re.findall(r'```([a-zA-Z0-9_-]*)\n(.*?)```', part, re.DOTALL)
                for lang, code in matches:
                    snippet_counter[0] += 1
                    ext = EXT_MAP.get(lang.lower().strip(), 'txt')
                    fname = f"code_{snippet_counter[0]:04d}_{lang or 'snippet'}.{ext}"
                    with open(os.path.join(code_dir, fname), "w", encoding="utf-8") as cf:
                        cf.write(code)
            elif isinstance(part, dict):
                c_type = part.get("content_type")
                if c_type == "image_asset_pointer":
                    fid = part.get("asset_pointer", "").replace("sediment://", "").strip()
                    if fid in file_map:
                        cat, fname = file_map[fid]
                        md_section.append(f"\n![Image]({cat}/{fname})\n")
                    else:
                        md_section.append(f"\n*[Asset Pointer: {fid}]*\n")
                elif c_type == "code":
                    code_text = part.get("text", "")
                    md_section.append(f"```python\n{code_text}\n```")
                    snippet_counter[0] += 1
                    fname = f"code_{snippet_counter[0]:04d}_interpreter.py"
                    with open(os.path.join(code_dir, fname), "w", encoding="utf-8") as cf:
                        cf.write(code_text)
                elif c_type == "execution_output":
                    md_section.append(f"**Execution Output:**\n```\n{part.get('text', '')}\n```")
                elif c_type == "tether_browsing_display":
                    md_section.append(f"**Browsing Result:**\n{part.get('result', '')}")
                else:
                    md_section.append(f"```json\n{json.dumps(part, indent=2)}\n```")

        md_section.append("\n---\n")
        return "\n".join(md_section)

    def process_conversations(self, conversations):
        print("\n=== Phase 2: Category Isolation & Incremental Binary Extraction ===")
        total = len(conversations)

        for idx, conv in enumerate(conversations, 1):
            conv_id = conv.get("id")
            title = conv.get("title", "Untitled")
            api_updated_at = parse_timestamp(conv.get("update_time"))
            safe_title = sanitize(title)

            prev_entry = self.state["conversations"].get(conv_id, {})
            prev_updated_at = parse_timestamp(prev_entry.get("updated_at"))
            files_extracted = prev_entry.get("files_extracted", False)

            if conv_id in self.state["conversations"] and api_updated_at <= prev_updated_at and files_extracted:
                continue

            if conv_id in self.existing_disk_folders:
                session_dir = self.existing_disk_folders[conv_id]
            else:
                session_dir = os.path.join(self.conv_root, f"{idx:04d}_{safe_title}_{conv_id}")
                self.existing_disk_folders[conv_id] = session_dir

            code_dir = os.path.join(session_dir, "code")
            cat_dirs = {
                "images": os.path.join(session_dir, "images"),
                "documents": os.path.join(session_dir, "documents"),
                "artifacts": os.path.join(session_dir, "artifacts")
            }
            os.makedirs(code_dir, exist_ok=True)
            for d in cat_dirs.values():
                os.makedirs(d, exist_ok=True)

            raw_dag_path = os.path.join(session_dir, "raw_dag.json")
            conv_data = None

            # Local-first: read existing local JSON to save API requests
            if os.path.exists(raw_dag_path) and (api_updated_at <= prev_updated_at or prev_updated_at == 0.0) and not files_extracted:
                try:
                    with open(raw_dag_path, "r", encoding="utf-8") as f:
                        conv_data = json.load(f)
                    print(f"[{idx}/{total}] [Local Corpus Backfill] {safe_title} ({conv_id})...")
                except Exception:
                    conv_data = None

            if not conv_data:
                status = "Updated" if conv_id in self.state["conversations"] else "New"
                print(f"[{idx}/{total}] [{status} API Sync] {safe_title} ({conv_id})...")
                conv_data = self.request(f"/conversation/{conv_id}")
                if not conv_data:
                    continue
                with open(raw_dag_path, "w", encoding="utf-8") as f:
                    json.dump(conv_data, f, indent=2, ensure_ascii=False)

            downloaded_registry = prev_entry.get("downloaded_files", [])
            messages = self.traverse_dag(conv_data)
            all_file_map = {}
            for msg in messages:
                node_files = self.extract_assets_for_node(msg, cat_dirs, downloaded_registry)
                all_file_map.update(node_files)

            snippet_counter = [0]
            md_lines = [
                f"# {title}",
                f"- **Conversation ID:** `{conv_id}`",
                f"- **Total Nodes:** {len(messages)}",
                f"- **Last Modified:** {datetime.fromtimestamp(api_updated_at).strftime('%Y-%m-%d %H:%M:%S') if api_updated_at else 'Unknown'}",
                "\n---\n"
            ]
            for msg in messages:
                md_lines.append(self.extract_message_payload(msg, code_dir, cat_dirs, snippet_counter, all_file_map))

            with open(os.path.join(session_dir, "transcript.md"), "w", encoding="utf-8") as f:
                f.write("\n".join(md_lines))

            self.state["conversations"][conv_id] = {
                "updated_at": api_updated_at,
                "title": title,
                "files_extracted": True,
                "downloaded_files": downloaded_registry
            }
            self.save_state()
            time.sleep(0.15)

    def extract_custom_gpts(self):
        print("\n=== Phase 3: Extracting Custom GPTs, Knowledge Files & Action Schemas ===")
        gizmos_data = self.request("/gizmos/mine", {"limit": 100}) or self.request("/gizmos/discovery")
        gizmos = gizmos_data.get("gizmos", []) if gizmos_data else []
        print(f"[✓] Found {len(gizmos)} Custom GPTs / Agents.")

        for idx, item in enumerate(gizmos, 1):
            gizmo = item.get("gizmo", item)
            gizmo_id = gizmo.get("id")
            name = gizmo.get("display", {}).get("name", "Agent")
            safe_name = sanitize(name)

            if gizmo_id in self.state["completed_agents"]:
                continue

            print(f"[{idx}/{len(gizmos)}] Fetching Agent & Knowledge: {safe_name} ({gizmo_id})...")
            full_gizmo = self.request(f"/gizmo/{gizmo_id}") or item

            with open(os.path.join(self.agent_root, f"{safe_name}_{gizmo_id}.json"), "w", encoding="utf-8") as f:
                json.dump(full_gizmo, f, indent=2, ensure_ascii=False)

            agent_files_dir = os.path.join(self.agent_root, f"{safe_name}_{gizmo_id}_files")
            os.makedirs(agent_files_dir, exist_ok=True)
            for file_meta in full_gizmo.get("files", []):
                fid = file_meta.get("id")
                fname = sanitize(file_meta.get("name", f"{fid}.bin"))
                if fid:
                    self.download_binary(fid, os.path.join(agent_files_dir, fname))
                    time.sleep(0.15)

            md = [
                f"# Agent: {name}",
                f"- **ID:** `{gizmo_id}`",
                f"- **Description:** {gizmo.get('display', {}).get('description', 'N/A')}",
                "\n## System Prompt / Instructions\n",
                f"```markdown\n{gizmo.get('instructions', '')}\n```\n",
                "\n## Tools & OpenAPI Action Schemas\n"
            ]
            for tool in gizmo.get("tools", []):
                md.append(f"### Tool Type: `{tool.get('type')}`")
                meta = tool.get("metadata", {})
                if meta:
                    md.append(f"```json\n{json.dumps(meta, indent=2)}\n```\n")

            with open(os.path.join(self.agent_root, f"{safe_name}_{gizmo_id}.md"), "w", encoding="utf-8") as f:
                f.write("\n".join(md))

            self.state["completed_agents"].append(gizmo_id)
            self.save_state()
            time.sleep(0.3)

    def run(self):
        conversations = self.fetch_all_conversations()
        self.process_conversations(conversations)
        self.extract_custom_gpts()
        print("\n" + "="*60)
        print(f"[✓] FULL-FIDELITY EXTRACTION COMPLETE")
        print(f"    - Tracked Conversations: {len(self.state['conversations'])}")
        print(f"    - Tracked Custom Agents: {len(self.state['completed_agents'])}")
        print(f"    - Output Location: {os.path.abspath(self.out_dir)}")
        print("="*60)


if __name__ == "__main__":
    if "--legacy" not in sys.argv:
        from backup_gui import BackupWindow
        BackupWindow().run()
        sys.exit(0)
    raw_token = os.environ.get("OPENAI_ACCESS_TOKEN", "").strip()
    if not raw_token:
        print("[!] No OPENAI_ACCESS_TOKEN environment variable found.")
        raw_token = input("Paste your accessToken (or the full $env: string): ").strip()

    token = clean_input_token(raw_token)
    if not token:
        print("[FATAL] No valid JWT access token provided.")
        sys.exit(1)

    account_id = os.environ.get("OPENAI_ACCOUNT_ID") or extract_account_id_from_jwt(token)
    print(f"[✓] Token loaded successfully.")
    print(f"[✓] Workspace Account ID resolved: {account_id or 'Personal/Default'}")

    extractor = FullFidelityExtractor(token, account_id)
    extractor.run()