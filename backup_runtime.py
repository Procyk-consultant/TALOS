# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Verified resumable extension of the existing ChatGPT conversation extractor."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import traceback
import zipfile
import tarfile
from contextlib import contextmanager
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import chatgpt_full_extractor as legacy
from file_selection import FileSelection


DEFAULT_SESSION_LIMIT = 250
MAX_SESSION_LIMIT = 10000


def parse_session_limit(value=DEFAULT_SESSION_LIMIT):
    """Accept a positive whole-number conversation count for the existing recent mode."""
    if isinstance(value, bool):
        raise ValueError("Enter a whole number between 1 and 10,000.")
    if isinstance(value, int):
        count = value
    elif isinstance(value, str) and value.strip().isascii() and value.strip().isdecimal():
        count = int(value.strip())
    else:
        raise ValueError("Enter a whole number between 1 and 10,000.")
    if count < 1 or count > MAX_SESSION_LIMIT:
        raise ValueError("Choose between 1 and 10,000 conversations (default: 250).")
    return count


class AuthenticationExpired(RuntimeError):
    pass


class BackupStopped(RuntimeError):
    pass


@contextmanager
def archive_lock(root):
    """Prevent two backups from updating the same archive simultaneously."""
    lockfile = Path(root) / "backup.active.lock"
    lockfile.parent.mkdir(parents=True, exist_ok=True)
    with lockfile.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("Another backup is currently writing this archive.") from error
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".backup_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(value, out, ensure_ascii=False, indent=2)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def file_hash(path):
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def valid_binary(path, mime=""):
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        return False
    with open(p, "rb") as source:
        magic = source.read(20)
    m = (mime or "").lower()
    if m == "image/png":
        if p.stat().st_size < 45 or not magic.startswith(bytes.fromhex("89504e470d0a1a0a")):
            return False
        if magic[12:16] != b"IHDR":
            return False
        with open(p, "rb") as source:
            source.seek(-12, os.SEEK_END)
            return source.read(12) == bytes.fromhex("0000000049454e44ae426082")
    if m == "image/jpeg":
        return magic.startswith(bytes.fromhex("ffd8ff"))
    if m == "image/webp":
        return (magic[:4] == b"RIFF" and magic[8:12] == b"WEBP" and
                len(magic) >= 12 and int.from_bytes(magic[4:8], "little") + 8 == p.stat().st_size)
    if m == "image/gif":
        return magic.startswith((b"GIF87a", b"GIF89a"))
    if m == "application/pdf":
        if not magic.startswith(b"%PDF-"):
            return False
        with p.open("rb") as source:
            source.seek(-min(2048, p.stat().st_size), os.SEEK_END)
            return b"%%EOF" in source.read()
    if m in ("application/zip", "application/x-zip-compressed") or m.startswith(
            "application/vnd.openxmlformats-officedocument."):
        try:
            with zipfile.ZipFile(p) as archive:
                if archive.testzip() is not None:
                    return False
                names = set(archive.namelist())
                if m.startswith("application/vnd.openxmlformats-officedocument."):
                    if "[Content_Types].xml" not in names:
                        return False
                    if "wordprocessingml" in m:
                        return "word/document.xml" in names
                    if "spreadsheetml" in m:
                        return "xl/workbook.xml" in names
                    if "presentationml" in m:
                        return "ppt/presentation.xml" in names
                return True
        except (OSError, ValueError, zipfile.BadZipFile):
            return False
    if m in ("application/x-tar", "application/x-gtar"):
        try:
            with tarfile.open(p, "r:*") as archive:
                return archive.next() is not None
        except (OSError, ValueError, tarfile.TarError):
            return False
    return True


def detect_image_mime(path):
    """Sniff trusted image signatures rather than assuming API-provided MIME values."""
    with open(path, "rb") as stream:
        head = stream.read(20)
    if head.startswith(bytes.fromhex("89504e470d0a1a0a")):
        return "image/png"
    if head.startswith(bytes.fromhex("ffd8ff")):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return None


def native_image_extension(mime):
    return {"image/png": ".png", "image/jpeg": ".jpg",
            "image/webp": ".webp", "image/gif": ".gif"}.get(mime)


class BackupRuntime(legacy.FullFidelityExtractor):
    """Owns conversation selection, recoverable extraction and verified assets."""

    def __init__(self, token="", account_id=None, out_dir=None, on_event=None,
                 pause_event=None, stop_event=None, file_types=None):
        self.on_event = on_event or (lambda event: None)
        self.pause_event = pause_event or threading.Event()
        self.pause_event.set()
        self.stop_event = stop_event or threading.Event()
        self.trace = None
        self.stats = {"processed": 0, "skipped": 0, "failed": 0,
                      "assets_ok": 0, "assets_missing": 0, "assets_excluded": 0,
                      "generated_artifacts_missing": 0, "generated_artifacts_excluded": 0,
                      "generated_artifacts_verified": 0,
                      "project_files_ok": 0, "project_files_missing": 0, "project_files_excluded": 0,
                      "gpt_files_ok": 0, "gpt_files_missing": 0, "gpt_files_excluded": 0}
        self.file_selection = FileSelection(file_types)
        self._download_provenance = {}
        folder = str(out_dir or Path(__file__).resolve().parent / "chatgpt_full_archive")
        resolved_account = account_id or legacy.extract_account_id_from_jwt(token or "")
        super().__init__(token or "", resolved_account, folder)
        self.trace = Path(self.out_dir) / "diagnostics" / "events.jsonl"
        self.trace.parent.mkdir(parents=True, exist_ok=True)

    def wants_file(self, filename="", mime=""):
        """Apply the immutable selection chosen when this backup started."""
        return self.file_selection.wants(filename, mime)

    def index_disk_folders(self):
        mapping = {}
        root = Path(self.conv_root)
        if not root.is_dir():
            return mapping
        for child in root.iterdir():
            if not child.is_dir():
                continue
            matched = re.search(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})$", child.name)
            if matched:
                mapping[matched.group(1)] = str(child)
                continue
            raw = child / "raw_dag.json"
            if raw.exists():
                try:
                    with raw.open(encoding="utf-8") as stream:
                        data = json.load(stream)
                    cid = data.get("conversation_id") or data.get("id")
                    if cid:
                        mapping[str(cid)] = str(child)
                except (OSError, ValueError):
                    pass
        return mapping

    def emit(self, kind, **properties):
        entry = {"at": datetime.now(timezone.utc).isoformat(), "event": kind}
        for key, value in properties.items():
            if key.lower() in ("token", "authorization", "cookie", "password", "url"):
                continue
            entry[key] = value
        self.on_event(entry)
        if self.trace:
            with open(self.trace, "a", encoding="utf-8") as out:
                out.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

    def report_exception(self, failure, stage, conversation_id=None):
        """Store an actionable stack trace locally without copying raw content or tokens."""
        details = "".join(traceback.format_exception(
            type(failure), failure, failure.__traceback__))
        if self.token:
            details = details.replace(self.token, "[REDACTED_SESSION_TOKEN]")
        details = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s]+",
                         r"\1[REDACTED]", details)
        record = {"at": datetime.now(timezone.utc).isoformat(),
                  "stage": stage, "exception_type": type(failure).__name__,
                  "conversation_id": conversation_id,
                  "traceback": details[:16000]}
        try:
            target = Path(self.out_dir) / "diagnostics" / "errors.jsonl"
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as out:
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def checkpoint(self):
        atomic_json(self.state_file, self.state)

    def save_raw_archive(self, destination, payload):
        """Retain a hashed history copy before replacing an earlier complete graph."""
        dest = Path(destination)
        if dest.is_file():
            previous_hash = file_hash(dest)
            history = dest.parent / "history" / ("raw_dag_" + previous_hash[:20] + ".json")
            if not history.is_file():
                history.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest, history)
        atomic_json(dest, payload)

    def gate(self):
        if self.stop_event.is_set():
            raise BackupStopped("Stop requested: previous checkpoints are preserved.")
        while not self.pause_event.wait(0.25):
            if self.stop_event.is_set():
                raise BackupStopped("Stop requested while paused.")

    def request(self, endpoint, params=None, max_retries=3):
        if not self.token:
            raise AuthenticationExpired("A ChatGPT session token is required for online access.")
        url = legacy.BACKEND_URL + endpoint
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        headers = {"Authorization": "Bearer " + self.token,
                   "Accept": "application/json",
                   "Content-Type": "application/json",
                   "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"}
        if self.account_id:
            headers["ChatGPT-Account-Id"] = self.account_id
        for attempt in range(max_retries):
            self.gate()
            self._last_backend_status = None
            self._last_backend_security_challenge = False
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=35) as response:
                    self._last_backend_status = response.status
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                self._last_backend_status = err.code
                if err.code == 403 and err.headers.get("cf-mitigated", "").lower() == "challenge":
                    self._last_backend_security_challenge = True
                    self.emit("source_security_challenge", status=403,
                              endpoint=endpoint.split("?")[0])
                    return None
                if err.code == 401:
                    if endpoint.startswith("/files/download/"):
                        self.emit("asset_access_denied", status=401)
                        return None
                    self.emit("authentication_expired", status=401)
                    raise AuthenticationExpired("ChatGPT access token expired; manual sign-in required.")
                if err.code == 404:
                    return None
                if err.code in (403, 400):
                    self.emit("source_denied", endpoint=endpoint.split("?")[0], status=err.code,
                              offset=(params or {}).get("offset"),
                              limit=(params or {}).get("limit"))
                    return None
                if err.code not in (429, 500, 502, 503, 504):
                    self.emit("source_http_error", status=err.code, endpoint=endpoint.split("?")[0])
                    return None
                self.emit("retryable_http_error", status=err.code, attempt=attempt + 1)
                if attempt + 1 == max_retries:
                    break
                delay = min(30.0, 3.0 * (attempt + 1))
                time.sleep(delay)
            except (TimeoutError, OSError, ValueError) as err:
                self._last_backend_status = 0
                self.emit("network_failure", error_type=type(err).__name__, attempt=attempt + 1)
                if attempt + 1 == max_retries:
                    break
                time.sleep(min(8, 2 * (attempt + 1)))
        return None

    def fetch_all_conversations(self, maximum=None):
        seen = set()
        result = []
        offset = 0
        page_size = 50
        for page in range(1000):
            self.gate()
            payload = self.request("/conversations",
                                   {"offset": offset, "limit": page_size, "order": "updated"})
            if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
                raise RuntimeError("ChatGPT did not return conversation page " + str(page + 1) +
                                   " (offset " + str(offset) + "). The backup was stopped safely. "
                                   "Check diagnostics for HTTP 403/401 or a changed page response.")
            items = payload["items"]
            if not items:
                break
            before = len(result)
            for item in items:
                cid = item.get("id") if isinstance(item, dict) else None
                if cid and cid not in seen:
                    seen.add(cid)
                    result.append(item)
                    if maximum and len(result) >= maximum:
                        break
            self.emit("index_page", page=page + 1, total=len(result))
            if maximum and len(result) >= maximum:
                break
            if len(items) < page_size:
                break
            if len(result) == before:
                raise RuntimeError("Repeated conversation page detected; no infinite pagination.")
            offset += len(items)
            self.gate()
            time.sleep(0.6)
        else:
            raise RuntimeError("Safety limit reached while indexing conversations.")
        self.emit("index_complete", total=len(result))
        return result

    def get_download_url(self, file_id):
        endpoint = "/files/download/" + urllib.parse.quote(str(file_id), safe="")
        conversation_id = getattr(self, "_current_conversation_id", None)
        origin = getattr(self, "_asset_origin", "")
        project_id = getattr(self, "_current_project_id", None)
        candidates = []
        if origin == "project_file" and project_id:
            candidates.append({"gizmo_id": project_id})
        if conversation_id:
            candidates.append({"conversation_id": conversation_id, "inline": "false"})
        candidates.append({"post_id": "", "inline": "false"})
        if not conversation_id and origin == "image_pointer":
            candidates.append({"inline": "false"})
        statuses = []
        challenged = False
        for params in candidates:
            self.gate()
            self._last_backend_status = None
            response = self.request(endpoint, params, max_retries=2)
            statuses.append(getattr(self, "_last_backend_status", None))
            if getattr(self, "_last_backend_security_challenge", False):
                challenged = True
                break
            if not isinstance(response, dict):
                continue
            signed = response.get("download_url") or response.get("url")
            if isinstance(signed, str) and signed.startswith("https://"):
                return signed
        if challenged:
            self._last_download_failure = "cloudflare_challenge"
        elif 403 in statuses:
            self._last_download_failure = "source_http_403_denied"
        elif 404 in statuses:
            self._last_download_failure = "source_http_404_missing"
        elif 401 in statuses:
            self._last_download_failure = "source_http_401_unauthorized"
        elif 0 in statuses:
            self._last_download_failure = "source_network_unavailable"
        else:
            self._last_download_failure = "no_signed_download_url"
        self.emit("asset_url_unavailable",
                  asset_ref=hashlib.sha256(str(file_id).encode()).hexdigest()[:12],
                  reason=self._last_download_failure)
        return None

    def binary_headers(self, signed_url):
        headers = {"User-Agent": "Mozilla/5.0"}
        parsed = urllib.parse.urlsplit(signed_url)
        if (parsed.scheme == "https" and parsed.hostname == "chatgpt.com" and
                parsed.port in (None, 443) and not parsed.username and not parsed.password and (
                parsed.path.startswith("/backend-api/estuary/") or
                parsed.path.startswith("/backend-api/files/"))):
            headers["Authorization"] = "Bearer " + self.token
            if self.account_id:
                headers["ChatGPT-Account-Id"] = self.account_id
        return headers

    def preserve_mismatched_image(self, temporary_path, destination, wanted_mime, actual_mime):
        """Preserve provider bytes and create the requested image-format derivative."""
        temporary = Path(temporary_path)
        target = Path(destination)
        extension = native_image_extension(actual_mime)
        if not extension or not valid_binary(temporary, actual_mime):
            return False
        checksum = file_hash(temporary)
        original = target.with_name(target.stem + ".source_" + checksum[:12] + extension)
        if original.is_file():
            if file_hash(original) != checksum:
                raise ValueError("Existing source asset checksum differs.")
            temporary.unlink()
        else:
            os.replace(temporary, original)
        provenance = {"original_filename": original.name, "original_mime": actual_mime,
                      "original_sha256": checksum, "converted": False}
        self._download_provenance[str(target)] = provenance
        fd, conversion_path = tempfile.mkstemp(
            prefix=".converted_", suffix=".part", dir=target.parent)
        os.close(fd)
        try:
            from PIL import Image
            with Image.open(original) as picture:
                picture.load()
                if picture.width * picture.height > 100_000_000:
                    raise ValueError("Image exceeds safe conversion dimensions.")
                if wanted_mime == "image/png":
                    picture.save(conversion_path, format="PNG")
                elif wanted_mime == "image/jpeg":
                    picture.convert("RGB").save(conversion_path, format="JPEG", quality=98)
                elif wanted_mime == "image/webp":
                    picture.save(conversion_path, format="WEBP", lossless=True)
                else:
                    return False
            if not valid_binary(conversion_path, wanted_mime):
                return False
            os.replace(conversion_path, target)
            provenance["converted"] = True
            self.emit("asset_format_converted", original_mime=actual_mime,
                      saved_mime=wanted_mime, original_bytes=original.stat().st_size)
            return True
        except (ImportError, OSError, ValueError) as failure:
            self.emit("asset_conversion_unavailable", error_type=type(failure).__name__,
                      source_preserved=True, original_mime=actual_mime)
            return False
        finally:
            if os.path.exists(conversion_path):
                os.unlink(conversion_path)

    def download_binary(self, file_id, target_path, max_retries=2, mime=""):
        self._last_download_failure = None
        if valid_binary(target_path, mime):
            return True
        if not self.wants_file(str(target_path), mime):
            self._last_download_failure = "excluded_by_user"
            return False
        signed = self.get_download_url(file_id)
        if not signed or not isinstance(signed, str) or not signed.startswith("https://"):
            return False
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(max_retries):
            self.gate()
            temp_path = None
            try:
                fd, temp_path = tempfile.mkstemp(prefix=".asset_", suffix=".part", dir=path.parent)
                with os.fdopen(fd, "wb") as stream:
                    signed_request = urllib.request.Request(signed)
                    for header, value in self.binary_headers(signed).items():
                        if header.lower() in ("authorization", "chatgpt-account-id"):
                            signed_request.add_unredirected_header(header, value)
                        else:
                            signed_request.add_header(header, value)
                    with urllib.request.urlopen(signed_request, timeout=45) as resp:
                        announced = resp.headers.get("Content-Length")
                        received = 0
                        while True:
                            self.gate()
                            block = resp.read(128 * 1024)
                            if not block:
                                break
                            received += len(block)
                            if received > 1_073_741_824:
                                raise ValueError("Asset exceeds the 1 GiB safety limit.")
                            stream.write(block)
                    stream.flush()
                    os.fsync(stream.fileno())
                if announced and int(announced) != received:
                    raise ValueError("Downloaded asset length mismatch.")
                if not valid_binary(temp_path, mime):
                    self._last_download_failure = "downloaded_binary_validation_failed"
                    actual = detect_image_mime(temp_path)
                    if actual and actual != mime and mime in (
                            "image/png", "image/jpeg", "image/webp"):
                        return self.preserve_mismatched_image(
                            temp_path, path, mime, actual)
                    raise ValueError("Downloaded asset failed its format/size validation.")
                os.replace(temp_path, path)
                return True
            except urllib.error.HTTPError as exc:
                if exc.headers.get("cf-mitigated", "").lower() == "challenge":
                    self._last_download_failure = "cloudflare_challenge"
                else:
                    self._last_download_failure = "signed_http_" + str(exc.code)
                self.emit("asset_download_blocked", status=exc.code,
                          reason=self._last_download_failure)
                if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                    time.sleep(min(10, 2 * (attempt + 1)))
                    continue
                break
            except (ValueError, OSError, TimeoutError) as exc:
                self._last_download_failure = "binary_" + type(exc).__name__
                self.report_exception(exc, "binary_download")
                self.emit("asset_download_error", error_type=type(exc).__name__, attempt=attempt + 1)
                if attempt + 1 < max_retries:
                    time.sleep(2)
            finally:
                if temp_path and os.path.exists(temp_path):
                    os.unlink(temp_path)
        return False

    def extract_assets_for_node(self, msg, cat_dirs, downloaded_registry):
        """Preserves the original map contract without claiming unavailable binaries."""
        metadata = (msg or {}).get("metadata") or {}
        content = (msg or {}).get("content") or {}
        parts = content.get("parts") or [] if isinstance(content, dict) else []
        mapping = {}
        pending = getattr(self, "_asset_pending", None)
        manifest = getattr(self, "_asset_manifest", None)
        if pending is None:
            pending = set()
        if manifest is None:
            manifest = {}
        sources = []
        for entry in metadata.get("attachments") or []:
            if not isinstance(entry, dict):
                continue
            fid = entry.get("file_id") or entry.get("id")
            if fid:
                sources.append((str(fid), entry.get("name") or "", entry.get("mime_type") or entry.get("type") or "", "upload", entry.get("library_file_id")))
        for part in parts:
            if not isinstance(part, dict) or part.get("content_type") != "image_asset_pointer":
                continue
            pointer = part.get("asset_pointer") or ""
            if not isinstance(pointer, str) or not pointer:
                continue
            fid = pointer.removeprefix("sediment://").strip()
            info = part.get("metadata") or {}
            dalle = info.get("dalle") or {} if isinstance(info, dict) else {}
            label = metadata.get("image_gen_title") or (dalle.get("gen_id") if isinstance(dalle, dict) else None) or ""
            sources.append((fid, label, part.get("mime_type") or "image/png", "image_pointer", None))
        for fid, name, mime, origin, library_file_id in sources:
            self.gate()
            if not fid:
                continue
            if fid in manifest:
                prev = manifest[fid]
                if prev["status"] == "ok":
                    mapping[fid] = (prev["category"], prev["filename"])
                continue
            category, ext = legacy.resolve_category_and_ext(mime, name)
            raw_name = legacy.sanitize(name, 80) if name else "asset"
            stem = Path(raw_name).stem or "asset"
            filename = legacy.sanitize(stem, 64) + "_" + hashlib.sha256(fid.encode()).hexdigest()[:12] + "." + ext
            path = Path(cat_dirs[category]) / filename
            if fid in downloaded_registry and not valid_binary(path, mime):
                downloaded_registry.remove(fid)
            self._asset_origin = origin
            already_saved = valid_binary(path, mime)
            selected = self.wants_file(name or filename, mime)
            excluded = not selected and not already_saved
            success = already_saved if excluded else self.download_binary(fid, str(path), mime=mime)
            from asset_recovery import classify_reference
            parsed_ref = classify_reference(fid)
            record = {"category": category, "filename": filename, "mime": mime,
                      "origin": origin,
                      "status": "excluded_by_user" if excluded else "ok" if success else "missing",
                      "original_name": name,
                      "library_file_id": library_file_id,
                      "reference_kind": parsed_ref.kind,
                      "source_file_id": parsed_ref.base_file_id,
                      "derivative_reference": parsed_ref.derivative}
            if excluded:
                record["failure_reason"] = None
                record["excluded_reason"] = "File extension deselected by user"
            elif not success:
                record["failure_reason"] = getattr(self, "_last_download_failure", None) or "download_unavailable"
            if str(path) in self._download_provenance:
                record["source_original"] = self._download_provenance[str(path)]
            if success:
                record["sha256"] = file_hash(path)
                mapping[fid] = (category, filename)
                if fid not in downloaded_registry:
                    downloaded_registry.append(fid)
                self.stats["assets_ok"] += 1
                self.emit("asset_saved", conversation=getattr(self, "_current_conversation_id", None),
                          category=category, bytes=path.stat().st_size)
            elif excluded:
                self.stats["assets_excluded"] += 1
                self.emit("asset_excluded", conversation=getattr(self, "_current_conversation_id", None),
                          category=category, origin=origin)
            else:
                pending.add(fid)
                self.stats["assets_missing"] += 1
                self.emit("asset_missing", conversation=getattr(self, "_current_conversation_id", None),
                          category=category, origin=origin)
            manifest[fid] = record
        return mapping

    def render_message(self, message, code_dir, cat_dirs, snippet_counter, file_map):
        safe = dict(message)
        safe["metadata"] = safe.get("metadata") or {}
        safe["author"] = safe.get("author") or {}
        safe["content"] = safe.get("content") or {}
        try:
            rendered = self.extract_message_payload(safe, code_dir, cat_dirs, snippet_counter, file_map)
        except (AttributeError, TypeError, KeyError, ValueError) as exc:
            self.emit("render_fallback", reason=type(exc).__name__)
            rendered = "### [RAW MESSAGE]\n" + json.dumps(message, ensure_ascii=False, indent=2) + "\n\n---\n"
        return rendered

    def prefetch_raw_conversations(self, conversations, force=False):
        """Preserve all obtainable original conversation graphs before slower asset work."""
        saved = 0
        skipped = 0
        failed = 0
        total = len(conversations)
        self.emit("raw_first_start", total=total)
        for ix, item in enumerate(conversations, 1):
            self.gate()
            self.emit("raw_scan_progress", position=ix, total=total)
            cid = item.get("id")
            if not cid:
                continue
            folder = Path(self.existing_disk_folders.get(cid) or
                          Path(self.conv_root) / (str(ix).zfill(4) + "_" +
                          legacy.sanitize(item.get("title") or "Untitled") + "_" + cid))
            self.existing_disk_folders[cid] = str(folder)
            destination = folder / "raw_dag.json"
            updated = legacy.parse_timestamp(item.get("update_time"))
            if destination.exists() and not force:
                try:
                    with destination.open(encoding="utf-8") as source:
                        original = json.load(source)
                    on_disk_time = legacy.parse_timestamp(original.get("update_time"))
                    if on_disk_time >= updated or (not updated and original.get("mapping")):
                        skipped += 1
                        continue
                except (OSError, ValueError, AttributeError):
                    self.emit("raw_prefetch_corrupt", conversation=cid)
            response = self.request("/conversation/" + urllib.parse.quote(str(cid), safe=""))
            if not isinstance(response, dict) or not isinstance(response.get("mapping"), dict):
                failed += 1
                self.emit("raw_prefetch_missing", conversation=cid, position=ix)
                continue
            try:
                self.save_raw_archive(destination, response)
                saved += 1
                self.emit("raw_prefetched", conversation=cid, position=ix, total=total)
            except OSError:
                failed += 1
                self.emit("raw_prefetch_write_failure", conversation=cid, position=ix)
        self.emit("raw_first_complete", saved=saved, skipped=skipped, failed=failed, total=total)
        return {"saved": saved, "skipped": skipped, "failed": failed}

    def process_conversations(self, conversations, offline=False):
        total = len(conversations)
        for index, conv in enumerate(conversations, 1):
            self.gate()
            cid = conv.get("id")
            if not cid:
                continue
            self._current_conversation_id = cid
            title = conv.get("title") or "Untitled"
            updated = legacy.parse_timestamp(conv.get("update_time"))
            prev = self.state["conversations"].get(cid) or {}
            folder = Path(self.existing_disk_folders.get(cid) or
                          Path(self.conv_root) / (str(index).zfill(4) + "_" + legacy.sanitize(title) + "_" + cid))
            self.existing_disk_folders[cid] = str(folder)
            raw_path = folder / "raw_dag.json"
            transcript = folder / "transcript.md"
            if (not offline and prev.get("files_extracted") is True and
                    prev.get("file_selection", "all") == self.file_selection.cache_key and
                    legacy.parse_timestamp(prev.get("updated_at")) >= updated and
                    raw_path.exists() and transcript.exists() and
                    (folder / "assets_manifest.json").exists() and
                    (folder / "transcript_full.md").exists() and
                    (folder / "generated_artifacts_manifest.json").exists()):
                self.stats["skipped"] += 1
                self.emit("conversation_skipped", conversation=cid,
                          number=index, total=total, reason="already_checkpointed")
                continue
            try:
                folder.mkdir(parents=True, exist_ok=True)
                conv_data = None
                if raw_path.exists():
                    try:
                        with raw_path.open(encoding="utf-8") as source:
                            local = json.load(source)
                        local_time = legacy.parse_timestamp(local.get("update_time"))
                        if offline or not updated or local_time >= updated or prev.get("updated_at") == updated:
                            conv_data = local
                    except (OSError, ValueError):
                        self.emit("corrupt_local_json", conversation=cid)
                if conv_data is None:
                    if offline:
                        self.emit("missing_local_source", conversation=cid)
                        continue
                    conv_data = self.request("/conversation/" + urllib.parse.quote(cid, safe=""))
                    if not isinstance(conv_data, dict) or not isinstance(conv_data.get("mapping"), dict):
                        self.stats["failed"] += 1
                        self.emit("conversation_fetch_failed", conversation=cid)
                        continue
                    self.save_raw_archive(raw_path, conv_data)
                dirs = {name: str(folder / name) for name in ("images", "documents", "artifacts")}
                code_dir = str(folder / "code")
                for path in list(dirs.values()) + [code_dir]:
                    os.makedirs(path, exist_ok=True)
                self._asset_manifest = {}
                self._asset_pending = set()
                registry = list(prev.get("downloaded_files") or [])
                messages = self.traverse_dag(conv_data)
                maps = {}
                if not offline:
                    for message in messages:
                        maps.update(self.extract_assets_for_node(message, dirs, registry))
                else:
                    # Offline mode repairs readable transcripts; it does not claim asset downloads.
                    for message in messages:
                        meta = message.get("metadata") or {}
                        for entry in meta.get("attachments") or []:
                            if isinstance(entry, dict) and (entry.get("file_id") or entry.get("id")):
                                self._asset_pending.add(entry.get("file_id") or entry.get("id"))
                        cont = message.get("content") or {}
                        if isinstance(cont, dict):
                            for part in cont.get("parts") or []:
                                if isinstance(part, dict) and part.get("content_type") == "image_asset_pointer":
                                    ptr = part.get("asset_pointer") or ""
                                    if ptr:
                                        self._asset_pending.add(ptr.removeprefix("sediment://"))
                lines = ["# " + title, "- Conversation ID: " + cid,
                         "- Message nodes: " + str(len(messages)), "\n---\n"]
                count = [0]
                for message in messages:
                    self.gate()
                    lines.append(self.render_message(message, code_dir, dirs, count, maps))
                temp = transcript.with_suffix(".md.part")
                with temp.open("w", encoding="utf-8") as out:
                    out.write("\n".join(lines))
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(temp, transcript)
                complete = len(self._asset_pending) == 0
                atomic_json(folder / "assets_manifest.json",
                            {"conversation_id": cid, "assets": self._asset_manifest,
                             "missing_asset_ids": sorted(self._asset_pending)})
                try:
                    from session_recovery_v2 import build_one as render_rich_session
                    richer = render_rich_session(
                        cid, folder.parent, target_override=folder,
                        source_root=self.conv_root)
                    self.emit("rich_transcript_written", conversation=cid,
                              tool_entries=richer["tool_entries_rendered"],
                              artifact_links=richer["generated_artifact_links"])
                    from asset_recovery import recover_sandbox
                    recovered = recover_sandbox(self, folder, conv_data, offline=offline)
                    self.emit("sandbox_artifacts_checked", conversation=cid,
                              attempted=recovered["attempts"],
                              downloaded=recovered["newly_saved"],
                              still_missing=recovered["missing"])
                    generated_missing = recovered["missing"]
                    self.stats["generated_artifacts_missing"] += recovered["missing"]
                    self.stats["generated_artifacts_excluded"] += recovered.get("excluded", 0)
                    self.stats["generated_artifacts_verified"] += recovered["verified_total"]
                    complete = complete and generated_missing == 0
                except (OSError, ValueError, TypeError, AttributeError) as rich_err:
                    complete = False
                    generated_missing = None
                    self.report_exception(rich_err, "rich_transcript", conversation_id=cid)
                    self.emit("rich_transcript_failed", conversation=cid,
                              error_type=type(rich_err).__name__)
                self.state["conversations"][cid] = {
                    "updated_at": updated or legacy.parse_timestamp(conv_data.get("update_time")),
                    "title": title, "files_extracted": complete and not offline,
                    "downloaded_files": registry,
                    "file_selection": self.file_selection.cache_key,
                    "status": "complete" if complete and not offline else "pending_assets",
                    "generated_artifacts_missing": generated_missing}
                self.checkpoint()
                self.stats["processed"] += 1
                self.emit("conversation_checkpointed", conversation=cid, number=index, total=total,
                          message_count=len(messages), assets_pending=len(self._asset_pending),
                          status="complete" if complete and not offline else "pending_assets")
            except (AuthenticationExpired, BackupStopped):
                raise
            except (OSError, AttributeError, TypeError, ValueError, KeyError) as exc:
                self.stats["failed"] += 1
                self.report_exception(exc, "conversation_processing", conversation_id=cid)
                self.emit("conversation_error", conversation=cid, error_type=type(exc).__name__)
                continue

    def run_mode(self, mode, conversation_id=None, session_limit=None):
        if session_limit is not None and mode != "latest250":
            raise ValueError("The custom conversation count applies only to Latest sessions.")
        recent_limit = (parse_session_limit(
            DEFAULT_SESSION_LIMIT if session_limit is None else session_limit)
            if mode == "latest250" else None)
        with archive_lock(self.out_dir):
            return self._run_locked(mode, conversation_id, recent_limit)

    def _run_locked(self, mode, conversation_id=None, recent_limit=None):
        self.emit("run_start", mode=mode,
                  requested_conversations=recent_limit if mode == "latest250" else None,
                  selected_file_types=self.file_selection.as_list(),
                  raw_only=self.file_selection.raw_only)
        try:
            if mode == "verify":
                return self.verify_archive()
            if mode == "inventory":
                from local_inventory import build_local_inventory
                return build_local_inventory(self.out_dir, self.emit, self.gate)
            if mode == "repair":
                local = []
                for cid, folder in self.existing_disk_folders.items():
                    raw = Path(folder) / "raw_dag.json"
                    if raw.exists() and (not (Path(folder) / "transcript.md").exists()):
                        e = self.state["conversations"].get(cid) or {}
                        local.append({"id": cid, "title": e.get("title") or cid,
                                      "update_time": e.get("updated_at") or 0})
                self.process_conversations(local, offline=True)
            elif mode == "single":
                if not conversation_id or not re.fullmatch(r"[a-fA-F0-9-]{36}", conversation_id):
                    raise ValueError("Enter one full ChatGPT conversation ID.")
                subject = {"id": conversation_id, "title": conversation_id}
                outcome = self.prefetch_raw_conversations([subject], force=True)
                if outcome["failed"]:
                    raise RuntimeError("The requested conversation could not be retrieved.")
                saved = Path(self.existing_disk_folders[conversation_id]) / "raw_dag.json"
                with saved.open(encoding="utf-8") as source:
                    current = json.load(source)
                subject["title"] = current.get("title") or conversation_id
                subject["update_time"] = current.get("update_time")
                self.process_conversations([subject], offline=False)
            elif mode in ("full", "latest250", "daily"):
                from chatgpt_projects import collect_project_index, download_project_files
                maximum = (recent_limit if mode == "latest250" else
                           DEFAULT_SESSION_LIMIT if mode == "daily" else None)
                regular = self.fetch_all_conversations(maximum)
                if mode == "full":
                    self.prefetch_raw_conversations(regular)
                project_chats, projects = collect_project_index(self)
                merged = {}
                for item in regular + project_chats:
                    if not isinstance(item, dict) or not item.get("id"):
                        continue
                    cid = str(item["id"])
                    before = merged.get(cid)
                    if not before or legacy.parse_timestamp(item.get("update_time")) > legacy.parse_timestamp(before.get("update_time")):
                        merged[cid] = item
                items = sorted(merged.values(),
                               key=lambda item: legacy.parse_timestamp(item.get("update_time")),
                               reverse=True)
                if maximum:
                    items = items[:maximum]
                self.emit("combined_index_complete", regular=len(regular),
                          projects=len(projects), total=len(items))
                self.prefetch_raw_conversations(project_chats if mode == "full" else items)
                self.process_conversations(items)
                project_result = download_project_files(self, projects) or {}
                self.stats["project_files_ok"] += project_result.get("downloaded", 0)
                self.stats["project_files_missing"] += project_result.get("missing", 0)
                self.stats["project_files_excluded"] += project_result.get("excluded", 0)
                gpt_result = self.extract_custom_gpts()
                gpt_downloads = (gpt_result or {}).get("files") or {}
                self.stats["gpt_files_ok"] += (gpt_downloads.get("downloaded", 0) +
                                                gpt_downloads.get("already_saved", 0))
                self.stats["gpt_files_missing"] += gpt_downloads.get("unavailable", 0)
                self.stats["gpt_files_excluded"] += gpt_downloads.get("excluded", 0)
            else:
                raise ValueError("Unknown mode: " + str(mode))
            self.emit("run_finished", mode=mode, **self.stats)
            return dict(self.stats)
        except (AuthenticationExpired, BackupStopped, RuntimeError, ValueError) as exc:
            self.emit("run_interrupted", mode=mode, reason=type(exc).__name__)
            raise

    def extract_custom_gpts(self):
        from gpt_inventory import collect_custom_gpts
        return collect_custom_gpts(self)

    def verify_archive(self):
        root = Path(self.conv_root)
        report = {"raw": 0, "transcripts": 0, "missing_transcripts": 0,
                  "image_files": 0, "invalid_images": 0, "manifest_assets": 0,
                  "missing_assets": 0, "excluded_assets": 0,
                  "broken_asset_hashes": 0,
                  "missing_manifest_files": 0, "orphan_transcripts": 0,
                  "generated_artifact_references": 0, "generated_artifacts_verified": 0,
                  "generated_artifacts_missing": 0, "generated_artifacts_excluded": 0,
                  "generated_artifacts_invalid": 0}
        for folder in root.iterdir() if root.is_dir() else ():
            self.gate()
            if not folder.is_dir():
                continue
            raw = folder / "raw_dag.json"
            transcript = folder / "transcript.md"
            if raw.is_file():
                report["raw"] += 1
                if not transcript.is_file():
                    report["missing_transcripts"] += 1
            if transcript.is_file():
                report["transcripts"] += 1
                if not raw.is_file():
                    report["orphan_transcripts"] += 1
            manifest_path = folder / "assets_manifest.json"
            if manifest_path.is_file():
                try:
                    info = json.loads(manifest_path.read_text(encoding="utf-8"))
                    report["missing_assets"] += len(info.get("missing_asset_ids") or [])
                    for record in (info.get("assets") or {}).values():
                        report["manifest_assets"] += 1
                        if record.get("status") == "excluded_by_user":
                            report["excluded_assets"] += 1
                            continue
                        if record.get("status") != "ok":
                            continue
                        binary = folder / record["category"] / record["filename"]
                        if not binary.exists():
                            report["missing_manifest_files"] += 1
                        elif (not valid_binary(binary, record.get("mime") or "") or
                              (record.get("sha256") and file_hash(binary) != record["sha256"])):
                            report["broken_asset_hashes"] += 1
                except (OSError, ValueError, KeyError, TypeError):
                    report["broken_asset_hashes"] += 1
            generated = folder / "generated_artifacts_manifest.json"
            if generated.is_file():
                try:
                    data = json.loads(generated.read_text(encoding="utf-8"))
                    for entry in data.get("generated_artifacts") or []:
                        report["generated_artifact_references"] += 1
                        if entry.get("status") == "excluded_by_user":
                            report["generated_artifacts_excluded"] += 1
                            continue
                        if entry.get("status") not in (
                                "verified_original_library_sha256", "verified_source_api"):
                            report["generated_artifacts_missing"] += 1
                            continue
                        copied = entry.get("copied_relative_path") or ""
                        file = (folder / copied).resolve()
                        if (not copied or not file.is_relative_to(folder.resolve())
                                or not file.is_file() or
                                file_hash(file) != entry.get("sha256")):
                            report["generated_artifacts_invalid"] += 1
                        else:
                            report["generated_artifacts_verified"] += 1
                except (OSError, ValueError, KeyError, TypeError):
                    report["generated_artifacts_invalid"] += 1
            images = folder / "images"
            if images.is_dir():
                for f in images.iterdir():
                    if f.is_file() and not f.name.endswith(".part"):
                        report["image_files"] += 1
                        mime = "image/jpeg" if f.suffix.lower() in (".jpg", ".jpeg") else "image/" + f.suffix.lstrip(".")
                        if not valid_binary(f, mime):
                            report["invalid_images"] += 1
        self.emit("verify_complete", **report)
        return report
