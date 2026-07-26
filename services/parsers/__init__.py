"""Parser library for the Mini UEBA ingestion pipeline.

Public surface:
- REGISTRY: the default ParserRegistry with all MVP parsers registered.
- sniff(): choose (source_type, payload_format) for an uploaded file.
- Result types (ParsedEvent / ParsedError) for pipeline consumers.

Add a new source by creating a BaseParser subclass in its own module and
registering it in registry.build_default_registry(). No pipeline change needed.
"""
from .base import BaseParser, ParsedError, ParsedEvent, ParseOutcome
from .registry import REGISTRY, ParserRegistry, build_default_registry
from .sniff import sniff

__all__ = [
    "REGISTRY",
    "ParserRegistry",
    "build_default_registry",
    "sniff",
    "BaseParser",
    "ParsedEvent",
    "ParsedError",
    "ParseOutcome",
]
