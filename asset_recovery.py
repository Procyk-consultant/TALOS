# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Recover conversation-scoped sandbox artifacts through authenticated script requests.

ROLE: Resolve generated-file references to verified local bytes without browser automation.
PATTERN: Infrastructure adapter with explicit retry and evidence contracts.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

SANDBOX_PREFIX = "sandbox:/mnt/data/"
FILE_ID = re.compile(r"file_[A-Za-z0-9_-]{10,}")
FORBIDDEN = re.compile(r"[<>:\"|?*\\\x00-\x1f]")
MAX_BYTES = 1_073_741_824


@dataclass(frozen=True)
class SourceReference:
    raw: str
    kind: str
    base_file_id: str | None = None
    derivative: str | None = None


def classify_reference(raw: str) -> SourceReference:
    value = str(raw or "").removeprefix("sediment://").strip()
    if value.startswith(SANDBOX_PREFIX):
        return SourceReference(value, "generated_sandbox")
    match = FILE_ID.search(value)
    if "#" in value and match:
        remainder = value[match.end():].lstrip("#")
        return SourceReference(value, "composite_image", match.group(), remainder or None)
    if value.startswith("file_"):
        return SourceReference(value, "ordinary_file", value)
    return SourceReference(value, "opaque_pointer")


def source_file_candidates(raw: str) -> tuple[str, ...]:
    """Try the unmodified reference first; never treat its base as equivalent evidence."""
    ref = classify_reference(raw)
    if ref.kind == "composite_image" and ref.base_file_id != ref.raw:
        return ref.raw, str(ref.base_file_id)
    return (ref.raw,)


def safe_artifact_path(source_url: str) -> Path | None:
    if not isinstance(source_url, str) or not source_url.startswith(SANDBOX_PREFIX):
        return None
    raw = urllib.parse.unquote(source_url[len(SANDBOX_PREFIX):])
    raw = raw.replace("\\", "/")
    parts = PurePosixPath(raw).parts
    if not raw or raw.startswith("/") or not parts or any(
        p in ("", ".", "..") or FORBIDDEN.search(p) for p in parts
    ):
        return None
    # Block Windows device names and trailing-dot aliases.
    if any(p.rstrip(" .").upper().split(".")[0] in
           {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10))} or p.endswith((" ", ".")) for p in parts):
        return None
    return Path(*parts)


def source_message_ids(graph: dict) -> dict[str, list[str]]:
    """Bind sandbox paths to messages that visibly mention them, without inference."""
    results: dict[str, list[str]] = {}
    mapping = graph.get("mapping") or {}
    for node in mapping.values():
        if not isinstance(node, dict) or not isinstance(node.get("message"), dict):
            continue
        msg = node["message"]
        content = msg.get("content") or {}
        if not isinstance(content, dict):
            continue
        values = [content.get("text")] + list(content.get("parts") or [])
        message_id = msg.get("id")
        if not message_id:
            continue
        for value in values:
            if not isinstance(value, str):
                continue
            for url in re.findall(r"sandbox:/mnt/data/[^\s)\]\"<>]+", value):
                url = url.rstrip(".,;")
                ids = results.setdefault(url, [])
                if message_id not in ids:
                    ids.append(str(message_id))
    return results


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(128 * 1024), b""):
            digest.update(piece)
    return digest.hexdigest()


def format_valid(path: Path) -> bool:
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        return False
    suffix = path.suffix.lower()
    with path.open("rb") as stream:
        head = stream.read(20)
    if head.lstrip().lower().startswith((b"<html", b"<!doctype html", b"{\"error\"")):
        return False
    if suffix == ".pdf":
        return head.startswith(b"%PDF-")
    if suffix in (".zip", ".docx", ".xlsx", ".pptx", ".jar"):
        try:
            with zipfile.ZipFile(path) as archive:
                if archive.testzip() is not None:
                    return False
                names = set(archive.namelist())
                if suffix in (".docx", ".xlsx", ".pptx"):
                    target = {".docx": "word/document.xml",
                              ".xlsx": "xl/workbook.xml",
                              ".pptx": "ppt/presentation.xml"}[suffix]
                    return "[Content_Types].xml" in names and target in names
                return True
        except (OSError, ValueError, zipfile.BadZipFile):
            return False
    if suffix == ".png":
        if not head.startswith(bytes.fromhex("89504e470d0a1a0a")):
            return False
        with path.open("rb") as stream:
            stream.seek(-min(12, path.stat().st_size), os.SEEK_END)
            return stream.read().endswith(bytes.fromhex("0000000049454e44ae426082"))
    if suffix in (".jpeg", ".jpg"):
        return head.startswith(bytes.fromhex("ffd8ff"))
    if suffix == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return True


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def _request(url: str, headers: dict[str, str]) -> tuple[int, Path | bytes, str, str]:
    """Bounded streaming to disk; never forward bearer tokens on redirects."""
    opener = urllib.request.build_opener(NoRedirect)
    request = urllib.request.Request(url, headers=headers)
    temporary = None
    completed = False
    try:
        with opener.open(request, timeout=40) as response:
            fd, temporary = tempfile.mkstemp(prefix="chatgpt_asset_", suffix=".part")
            length = 0
            with os.fdopen(fd, "wb") as sink:
                while True:
                    block = response.read(128 * 1024)
                    if not block:
                        break
                    length += len(block)
                    if length > MAX_BYTES:
                        raise ValueError("Source exceeds the 1 GiB limit")
                    sink.write(block)
                sink.flush()
                os.fsync(sink.fileno())
            completed = True
            return response.status, Path(temporary), response.headers.get("Content-Type", ""), ""
    except urllib.error.HTTPError as error:
        if error.headers.get("cf-mitigated", "").lower() == "challenge":
            return error.code, b"", "cloudflare_challenge", ""
        if error.code in (301, 302, 303, 307, 308):
            return error.code, b"", "", error.headers.get("Location", "")
        return error.code, b"", "", ""
    except (OSError, TimeoutError, ValueError):
        return 0, b"", "", ""
    finally:
        if temporary and not completed:
            Path(temporary).unlink(missing_ok=True)
        # The successful caller owns and removes its temporary file.


def _obtain(runtime, endpoint: str, parameters: dict[str, str]) -> tuple[Path | bytes | None, str]:
    def discard(value):
        if isinstance(value, Path):
            value.unlink(missing_ok=True)

    def preview(value, limit=96):
        if isinstance(value, Path):
            with value.open("rb") as stream:
                return stream.read(limit)
        return value[:limit]

    query = urllib.parse.urlencode(parameters)
    url = "https://chatgpt.com/backend-api" + endpoint + "?" + query
    headers = {"Authorization": "Bearer " + runtime.token, "Accept": "*/*",
               "User-Agent": "Mozilla/5.0"}
    if runtime.account_id:
        headers["ChatGPT-Account-Id"] = runtime.account_id
    status, payload, mime, redirect = _request(url, headers)
    if redirect or (status == 200 and "json" in mime.lower()):
        signed = redirect
        if not signed:
            try:
                if isinstance(payload, Path) and payload.stat().st_size > 262144:
                    raise ValueError("JSON metadata exceeded the bounded size")
                raw = payload.read_bytes() if isinstance(payload, Path) else payload
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    signed = (parsed.get("download_url") or parsed.get("signed_url")
                              or parsed.get("url") or "")
            except (ValueError, TypeError, OSError):
                discard(payload)
                return None, "invalid_json_download_metadata"
        discard(payload)
        parts = urllib.parse.urlsplit(str(signed))
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            return None, "untrusted_download_redirect"
        # Authorize only known first-party ChatGPT file routes; never send the
        # access token to third-party signed URLs. Redirects are disabled.
        first_party = (parts.hostname == "chatgpt.com" and parts.port in (None, 443)
                       and (parts.path.startswith("/backend-api/estuary/")
                            or parts.path.startswith("/backend-api/files/")))
        signed_headers = (runtime.binary_headers(str(signed)) if first_party else
                          {"User-Agent": "Mozilla/5.0"})
        status, payload, mime, _ = _request(str(signed), signed_headers)
    if status != 200:
        discard(payload)
        if mime == "cloudflare_challenge":
            return None, "cloudflare_challenge"
        return None, "http_" + str(status or "network_error")
    size = payload.stat().st_size if isinstance(payload, Path) else len(payload)
    if not 0 < size <= MAX_BYTES:
        discard(payload)
        return None, "empty_or_excessive_file"
    first = preview(payload).lstrip().lower()
    if "text/html" in mime.lower() or first.startswith((b"<html", b"<!doctype html")):
        discard(payload)
        return None, "html_instead_of_file"
    if "application/json" in mime.lower():
        discard(payload)
        return None, "json_instead_of_file"
    return payload, "ok"


def _store(path: Path, payload: Path | bytes) -> tuple[bool, str]:
    checksum = file_sha256(payload) if isinstance(payload, Path) else hashlib.sha256(payload).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if file_sha256(path) == checksum and format_valid(path):
            return True, "already_verified"
        return False, "existing_destination_conflict"
    fd, tmp = tempfile.mkstemp(prefix=".asset_recovery_", suffix=path.suffix, dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            if isinstance(payload, Path):
                with payload.open("rb") as original:
                    shutil.copyfileobj(original, stream, length=128 * 1024)
            else:
                stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        candidate = Path(tmp)
        if file_sha256(candidate) != checksum or not format_valid(candidate):
            return False, "invalid_file_format"
        os.replace(tmp, path)
        return True, "downloaded"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def recover_sandbox(runtime, folder: Path, graph: dict, offline: bool = False,
                    max_requests: int = 100) -> dict:
    """Update only the generated-artifact manifest; preserve original DAG and assets."""
    import backup_runtime
    manifest_path = folder / "generated_artifacts_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_messages = source_message_ids(graph)
    tried = saved = excluded = 0
    failures: dict[str, int] = {}
    security_block = None
    for entry in manifest.get("generated_artifacts") or []:
        runtime.gate()
        if not isinstance(entry, dict):
            continue
        source = entry.get("source_url")
        relative = safe_artifact_path(source)
        if relative is None:
            entry["recovery_error"] = "unsafe_artifact_path"
            failures["unsafe_artifact_path"] = failures.get("unsafe_artifact_path", 0) + 1
            continue
        existing = entry.get("copied_relative_path")
        if entry.get("status") in ("verified_original_library_sha256", "verified_source_api") and existing:
            verified = (folder / existing).resolve()
            if verified.is_relative_to(folder.resolve()) and verified.is_file() and (
                    entry.get("sha256") == file_sha256(verified)):
                continue
        if not getattr(runtime, "wants_file", lambda *_: True)(relative.as_posix()):
            entry["status"] = "excluded_by_user"
            entry["excluded_reason"] = "File extension deselected by user"
            entry.pop("recovery_error", None)
            excluded += 1
            continue
        if entry.get("status") == "excluded_by_user":
            entry["status"] = "referenced_not_downloaded"
            entry.pop("excluded_reason", None)
        if security_block:
            entry["recovery_error"] = "paused_after_" + security_block
            continue
        if offline or not runtime.token:
            entry["recovery_error"] = "offline_or_no_token"
            continue
        message_ids = source_messages.get(source) or []
        if not message_ids:
            entry["recovery_error"] = "no_origin_message"
            failures["no_origin_message"] = failures.get("no_origin_message", 0) + 1
            continue
        recovered = False
        last = "unavailable"
        for msg_id in message_ids[:2]:
            # Live verification established the interpreter route; the legacy
            # download_from_sandbox/v2 route returned HTTP 404.
            for endpoint in ("/conversation/" + urllib.parse.quote(str(graph.get("conversation_id") or graph.get("id") or ""), safe="") + "/interpreter/download",):
                if tried >= max_requests:
                    last = "request_budget_exhausted"
                    break
                runtime.gate()
                tried += 1
                data, reason = _obtain(runtime, endpoint,
                                       {"sandbox_path": "/mnt/data/" + relative.as_posix(),
                                        "message_id": msg_id})
                if data is None:
                    last = reason
                    if reason in ("http_401", "http_403", "cloudflare_challenge"):
                        break
                    continue
                try:
                    ok, outcome = _store(folder / "artifacts" / relative, data)
                finally:
                    if isinstance(data, Path):
                        data.unlink(missing_ok=True)
                last = outcome
                if ok:
                    destination = folder / "artifacts" / relative
                    entry.update({"status": "verified_source_api",
                                  "copied_relative_path": str(destination.relative_to(folder)),
                                  "sha256": file_sha256(destination),
                                  "bytes": destination.stat().st_size,
                                  "source_class": "conversation_sandbox_endpoint"})
                    entry.pop("recovery_error", None)
                    saved += 1
                    recovered = True
                break
            if recovered or last in ("http_401", "http_403", "cloudflare_challenge",
                                      "request_budget_exhausted", "existing_destination_conflict"):
                break
        if not recovered:
            entry["recovery_error"] = last
            failures[last] = failures.get(last, 0) + 1
            if last in ("cloudflare_challenge", "http_401"):
                security_block = last
        if tried >= max_requests:
            break
    verified = 0
    for entry in manifest.get("generated_artifacts") or []:
        if entry.get("status") not in ("verified_source_api", "verified_original_library_sha256"):
            continue
        stored = entry.get("copied_relative_path")
        target = (folder / stored).resolve() if stored else None
        if target and target.is_relative_to(folder.resolve()) and target.is_file() and (
                entry.get("sha256") == file_sha256(target)):
            verified += 1
    manifest["artifacts_binary_verified"] = verified
    manifest["artifacts_excluded_by_user"] = excluded
    manifest["last_recovery"] = {"attempts": tried, "newly_saved": saved,
                                 "excluded": excluded,
                                 "failure_counts": failures,
                                 "security_block": security_block}
    backup_runtime.atomic_json(manifest_path, manifest)
    return {"attempts": tried, "newly_saved": saved, "verified_total": verified,
            "excluded": excluded,
            "missing": max(0, len(manifest.get("generated_artifacts") or []) - verified - excluded),
            "failure_counts": failures, "security_block": security_block}
