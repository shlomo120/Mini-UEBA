"""Parser registry — the single lookup point for choosing a parser.

Adding a new source is: write a BaseParser subclass in its own module, then
register it here (or call `register()` at import time). Nothing else in the
pipeline needs to change. Lookup is by explicit parser name (when a connector
pins one) or by (source_type, payload_format) hint.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .base import BaseParser, MatchResult, NO_MATCH


class ParserRegistry:
    def __init__(self) -> None:
        self._by_name: Dict[str, BaseParser] = {}
        self._by_hint: Dict[Tuple[str, str], BaseParser] = {}

    def register(self, parser: BaseParser) -> None:
        self._by_name[parser.name] = parser
        for fmt in parser.payload_formats:
            self._by_hint[(parser.source_type, fmt)] = parser

    def get_by_name(self, name: str) -> Optional[BaseParser]:
        return self._by_name.get(name)

    def get(self, source_type: str, payload_format: str) -> Optional[BaseParser]:
        return self._by_hint.get((source_type, payload_format))

    def names(self) -> List[str]:
        return sorted(self._by_name)

    def select(
        self, filename: str, content: bytes, meta: Optional[Dict] = None
    ) -> Tuple[Optional[BaseParser], MatchResult]:
        """Auto-selection strategy: ask every parser how confidently it can
        handle this payload (via match()) and return the highest scorer. Ties
        break by registration order. Returns (None, NO_MATCH) if nothing matched.
        """
        best: Optional[BaseParser] = None
        best_match: MatchResult = NO_MATCH
        head = content[:4096]
        for parser in self._by_name.values():
            m = parser.match(filename or "", head, meta)
            if m.confidence > best_match.confidence:
                best, best_match = parser, m
        return best, best_match


def build_default_registry() -> ParserRegistry:
    """Wire up all MVP parsers. Import here (not at module top) to keep the
    dependency graph explicit and avoid import cycles."""
    from .windows_xml import WindowsEvtxXmlParser
    from .windows_clixml import WindowsClixmlParser
    from .syslog_rfc import SyslogParser
    from .webhook_json import WebhookJsonParser
    from .generic_json import GenericJsonParser
    from .generic_csv import GenericCsvParser
    from .snmp_trap import SnmpTrapParser

    reg = ParserRegistry()
    for p in (
        WindowsEvtxXmlParser(),
        WindowsClixmlParser(),
        SyslogParser(),
        WebhookJsonParser(),
        GenericJsonParser(),
        GenericCsvParser(),
        SnmpTrapParser(),
    ):
        reg.register(p)
    return reg


REGISTRY = build_default_registry()
