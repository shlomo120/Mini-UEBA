"""Windows channel profiles + a universal EventData field map.

This is the seam that lets ONE EVTX XML parser normalize Security, System,
PowerShell/Operational, and Sysmon/Operational without per-channel parser
classes (the "no parser spaghetti" rule):

- CHANNEL_PROFILES carries only *taxonomy* per channel (product, source_subtype,
  default category). Adding a channel = one dict entry.
- UNIVERSAL_FIELD_MAP maps each canonical field to the EventData `Name`
  candidates seen across channels, resolved first-match-wins. Adding a source's
  field name = one list entry. This is the "future-ready Sysmon hook": Sysmon's
  Image/CommandLine/SourceIp/DestinationIp are already mapped here, so Sysmon XML
  normalizes richly today and a dedicated binary-EVTX Sysmon parser can plug in
  later via the registry without changing this mapping.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ChannelProfile:
    product: str
    source_subtype: str
    default_category: str


_DEFAULT = ChannelProfile("windows", "windows_evtx", "Windows")

CHANNEL_PROFILES: Dict[str, ChannelProfile] = {
    "Security": ChannelProfile("windows_security", "windows_security_evtx", "Security"),
    "System": ChannelProfile("windows_system", "windows_system_evtx", "System"),
    "Application": ChannelProfile("windows_application", "windows_application_evtx", "Application"),
    "Microsoft-Windows-PowerShell/Operational":
        ChannelProfile("windows_powershell", "windows_powershell_operational", "PowerShell & Scripts"),
    "Windows PowerShell":
        ChannelProfile("windows_powershell", "windows_powershell_classic", "PowerShell & Scripts"),
    "Microsoft-Windows-Sysmon/Operational":
        ChannelProfile("windows_sysmon", "windows_sysmon_operational", "Sysmon"),
}

# canonical field -> ordered EventData `Name` candidates (first non-empty wins).
UNIVERSAL_FIELD_MAP: Dict[str, List[str]] = {
    "target_user": ["TargetUserName", "MemberName", "NewTargetUserName"],
    "src_ip": ["IpAddress", "SourceAddress", "SourceIp", "SourceNetworkAddress"],
    "dst_ip": ["DestAddress", "DestinationIp"],
    "logon_type": ["LogonType"],
    "auth_package": ["AuthenticationPackageName"],
    "process_name": ["NewProcessName", "ProcessName", "Image"],
    # ScriptBlockText (PowerShell 4104) is the executed script — treated as the
    # command line for investigation/correlation purposes.
    "command_line": ["CommandLine", "ScriptBlockText"],
    # A direct user field (Sysmon 'User') is preferred over the heuristic; the
    # parser falls back to extract_user() when none of these are present.
    "user_direct": ["User"],
}

# Extra source-native fields worth pinning into extracted_fields with stable keys
# for the raw-details panel (they stay in normalized_json too).
NOTABLE_FIELDS = [
    "ServiceName", "TaskName", "GroupName", "TargetGroupName",
    "ScriptBlockText", "Path", "Hashes", "TargetFilename", "QueryName",
]


def profile_for(channel: Optional[str]) -> ChannelProfile:
    if channel and channel in CHANNEL_PROFILES:
        return CHANNEL_PROFILES[channel]
    return _DEFAULT


def resolve_field(data: Dict[str, str], canonical: str) -> Optional[str]:
    for name in UNIVERSAL_FIELD_MAP.get(canonical, []):
        val = data.get(name)
        if val and val.strip():
            return val.strip()
    return None


# Windows System <Level> -> canonical severity (used when the EventID is not in
# the catalog, e.g. System/Sysmon events).
LEVEL_SEVERITY = {"1": "critical", "2": "high", "3": "medium", "4": "info", "5": "info", "0": "info"}
