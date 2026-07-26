"""Parser interface and result types.

Every parser turns one raw payload (a whole file, or a single webhook/syslog
message) into a stream of outcomes. Each input record yields EITHER a parsed
event OR a parse error — never nothing. That is the contract that guarantees
"no silent event loss": the pipeline counts len(events)+len(errors) and the sum
must account for every record the parser saw.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterator, Optional, Union

from services.common.canonical import CanonicalEvent


@dataclass
class ParsedEvent:
    event: CanonicalEvent


@dataclass
class ParsedError:
    reason: str
    raw_fragment: str
    record_index: Optional[int] = None
    detail: Dict[str, str] = field(default_factory=dict)


ParseOutcome = Union[ParsedEvent, ParsedError]


@dataclass
class MatchResult:
    """A parser's self-assessed fitness for a payload, used by the registry's
    auto-selection strategy. `confidence` is 0..1; the registry picks the highest.
    `payload_format` is the concrete format the parser would use, and `reason` is
    a short human explanation for debugging why a parser was (not) chosen.
    """
    confidence: float = 0.0
    payload_format: str = ""
    reason: str = ""

    @property
    def matched(self) -> bool:
        return self.confidence > 0.0


NO_MATCH = MatchResult(0.0, "", "no match")


class BaseParser:
    """Base class for all parsers.

    Subclasses set `name`, `version`, `source_type`, `source_subtype`, implement
    `parse()`, and SHOULD override `match()` so the registry can auto-select them
    by content. `payload_formats` lists the format hints for direct lookup.
    """

    name: str = "base"
    version: str = "0.0.0"
    source_type: str = ""
    source_subtype: str = ""
    payload_formats: tuple = ()

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        raise NotImplementedError

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        """Return how confidently this parser can handle the given payload.

        `head` is the first few KB of the raw content. Default is NO_MATCH so a
        parser is only auto-selected once it opts in. Parsers reachable only via
        an explicit endpoint/connector (e.g. the webhook parser) may leave this
        as NO_MATCH and rely on name/hint lookup instead.
        """
        return NO_MATCH

    # Convenience for subclasses: build a CanonicalEvent pre-stamped with this
    # parser's provenance and source taxonomy.
    def _new_event(self, **kwargs) -> CanonicalEvent:
        base = dict(
            source_type=self.source_type,
            source_subtype=self.source_subtype,
            parser_name=self.name,
            parser_version=self.version,
        )
        base.update(kwargs)
        return CanonicalEvent(**base)
