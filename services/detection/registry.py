"""Rule registry — the catalog of all detection rules (A1-R1).

Adding a rule = write a Rule subclass in the right family module, add it to that
module's RULES list. It's picked up here automatically.
"""
from __future__ import annotations

from typing import Dict, List

from .rule_base import Rule
from .rules.authentication import RULES as _AUTH
from .rules.lateral import RULES as _LATERAL
from .rules.privilege import RULES as _PRIVILEGE
from .rules.tamper import RULES as _TAMPER

ALL_RULES: List[Rule] = [*_AUTH, *_PRIVILEGE, *_LATERAL, *_TAMPER]


class RuleRegistry:
    def __init__(self, rules: List[Rule]) -> None:
        self._by_code: Dict[str, Rule] = {r.code: r for r in rules}

    def get(self, code: str) -> Rule:
        return self._by_code[code]

    def all(self) -> List[Rule]:
        return list(self._by_code.values())

    def codes(self) -> List[str]:
        return list(self._by_code.keys())


REGISTRY = RuleRegistry(ALL_RULES)
