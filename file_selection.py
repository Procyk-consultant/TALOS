# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Determine user-selected binary file types without changing conversation extraction.

ROLE: Classify and include/exclude binary source references by file extension.
PATTERN: Pure domain policy, independent of network, storage, or Tkinter UI.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import unquote
from typing import Iterable

# One check box per extension or closely related extension family.
FILE_TYPE_OPTIONS = (
    ("png", "PNG (.png)", (".png",)),
    ("jpeg", "JPEG (.jpg, .jpeg)", (".jpg", ".jpeg", ".jpe")),
    ("webp", "WebP (.webp)", (".webp",)),
    ("gif", "GIF (.gif)", (".gif",)),
    ("images_other", "Other images", (".bmp", ".tif", ".tiff", ".heic", ".avif", ".ico", ".svg", ".apng")),
    ("pdf", "PDF (.pdf)", (".pdf",)),
    ("zip", "ZIP (.zip)", (".zip",)),
    ("archives_other", "Other archives", (".7z", ".rar", ".tar", ".tgz", ".gz", ".bz2", ".xz", ".jar")),
    ("python", "Python / Notebooks", (".py", ".ipynb")),
    ("javascript", "JavaScript / TypeScript", (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")),
    ("web_code", "HTML / CSS", (".html", ".htm", ".css", ".scss", ".sass")),
    ("code_other", "Other code / scripts", (".c", ".h", ".cpp", ".hpp", ".cs", ".java", ".kt",
                                              ".go", ".rs", ".swift", ".rb", ".php", ".sh",
                                              ".ps1", ".bat", ".cmd", ".sql", ".lua")),
    ("structured_text", "JSON / YAML / XML", (".json", ".jsonl", ".yaml", ".yml", ".xml", ".toml", ".ini")),
    ("text", "Markdown / text", (".md", ".txt", ".log", ".rst", ".rtf")),
    ("office", "Office documents / slides", (".docx", ".doc", ".pptx", ".ppt", ".odt", ".odp", ".epub")),
    ("excel", "Excel (.xlsx, .xls)", (".xlsx", ".xls", ".xlsm", ".ods")),
    ("csv", "CSV / tabular data", (".csv", ".tsv", ".parquet", ".feather", ".sqlite", ".db")),
    ("media", "Audio / video", (".mp3", ".wav", ".flac", ".ogg", ".mp4", ".mov", ".webm", ".mkv", ".avi")),
    ("other", "Other / unknown types", ()),
)

ALL_TYPE_KEYS = tuple(row[0] for row in FILE_TYPE_OPTIONS)
EXT_TO_TYPE = {suffix: key for key, _label, suffixes in FILE_TYPE_OPTIONS for suffix in suffixes}

MIME_TYPES = {
    "application/pdf": "pdf",
    "application/zip": "zip",
    "application/x-zip-compressed": "zip",
    "application/json": "structured_text",
    "text/csv": "csv",
    "text/plain": "text",
    "text/markdown": "text",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "office",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "office",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "excel",
    "application/vnd.ms-excel": "excel",
}


def classify_file_type(filename: str = "", mime: str = "") -> str:
    """Prefer the original extension, then an explicit MIME type, then 'other'."""
    name = unquote(str(filename or "")).split("?", 1)[0].split("#", 1)[0]
    suffix = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    if suffix in EXT_TO_TYPE:
        return EXT_TO_TYPE[suffix]
    kind = str(mime or "").split(";", 1)[0].strip().lower()
    if kind in MIME_TYPES:
        return MIME_TYPES[kind]
    if kind.startswith("image/"):
        value = "." + kind.split("/", 1)[1]
        return EXT_TO_TYPE.get(value, "images_other")
    if kind.startswith(("audio/", "video/")):
        return "media"
    if kind.startswith("text/"):
        return "text"
    return "other"


class FileSelection:
    """Immutable per-run set of allowed file-extension families."""

    def __init__(self, enabled: Iterable[str] | None = None):
        self.enabled = frozenset(ALL_TYPE_KEYS if enabled is None else enabled)
        invalid = self.enabled.difference(ALL_TYPE_KEYS)
        if invalid:
            raise ValueError("Unsupported file type selections: " + ", ".join(sorted(invalid)))

    def wants(self, filename: str = "", mime: str = "") -> bool:
        return classify_file_type(filename, mime) in self.enabled

    @property
    def cache_key(self) -> str:
        if len(self.enabled) == len(ALL_TYPE_KEYS):
            return "all"
        return ",".join(sorted(self.enabled))

    @property
    def raw_only(self) -> bool:
        return not self.enabled

    def as_list(self) -> list[str]:
        return sorted(self.enabled)
