"""Content/filename format sniffing for file imports.

Given a filename and the first bytes of an uploaded file, pick the best
(source_type, payload_format) so the registry can resolve a parser. This keeps
the legacy "just drop a file and go" workflow: the analyst does not have to say
what kind of file it is. An explicit parser override (from a connector config)
always wins over sniffing.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

_EXT_HINTS = {
    ".xml": ("file_import", "xml"),
    ".evtx": ("file_import", "xml"),
    ".clixml": ("file_import", "clixml"),
    ".json": ("file_import", "json"),
    ".jsonl": ("file_import", "jsonl"),
    ".ndjson": ("file_import", "jsonl"),
    ".csv": ("file_import", "csv"),
    ".log": ("syslog", "syslog"),
    ".syslog": ("syslog", "syslog"),
}


def sniff(filename: str, head: bytes) -> Tuple[str, str]:
    """Return (source_type, payload_format)."""
    name = (filename or "").lower()
    for ext, hint in _EXT_HINTS.items():
        if name.endswith(ext):
            source_type, fmt = hint
            # Refine XML into evtx vs clixml by peeking at content.
            if fmt == "xml":
                return _refine_xml(head)
            return source_type, fmt

    # No/unknown extension: sniff content.
    text = head.decode("utf-8", "replace").lstrip("﻿").strip()
    # Syslog PRI (<34>...) must be checked BEFORE the generic '<' XML branch, or a
    # syslog line gets misrouted to the XML parser (real XML tags start with a
    # letter or '<?xml', never '<'+digits).
    if re.match(r"^<\d{1,3}>", text):
        return ("syslog", "syslog")
    if text.startswith("<"):
        return _refine_xml(head)
    if text.startswith("{") or text.startswith("["):
        return ("file_import", "json")
    if "," in text.splitlines()[0] if text else False:
        return ("file_import", "csv")
    return ("syslog", "syslog")  # safest catch-all: preserved as raw syslog


def _refine_xml(head: bytes) -> Tuple[str, str]:
    text = head.decode("utf-8", "replace")
    if "<Objs" in text[:2000]:
        return ("file_import", "clixml")
    return ("file_import", "xml")
