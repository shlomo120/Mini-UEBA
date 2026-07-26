"""Windows Event ID catalog - Python port of the current tool's EVENT_DICTIONARY
and getEventInfo() fallback logic (index.html).

This is the parity anchor for title/category/severity/channel enrichment: given
a numeric Windows EventID, return the same metadata the standalone tool shows.
FULL catalog: all 104 EventIDs from index.html are ported here (captured in
tests/fixtures/legacy-golden/catalog.json), plus 2 additive rule-used ids. The
getEventInfo() range-based fallback is reproduced exactly so unknown IDs behave
identically to the current tool.
"""
from __future__ import annotations

from typing import Dict, TypedDict


class EventInfo(TypedDict):
    title: str
    category: str
    channel: str
    severity: str


# Full port of index.html EVENT_DICTIONARY (104 ids) + 2 additive rule-used ids.
EVENT_DICTIONARY: Dict[int, EventInfo] = {
    19: {"title": "Windows Update Installed Successfully", "category": "Windows Update", "channel": "System", "severity": "info"},
    20: {"title": "Windows Update Installation Failed", "category": "Windows Update", "channel": "System", "severity": "medium"},
    21: {"title": "RDP Logon Succeeded", "category": "RDP & Remote Access", "channel": "Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational", "severity": "low"},
    24: {"title": "RDP Session Disconnected", "category": "RDP & Remote Access", "channel": "Microsoft-Windows-TerminalServices-LocalSessionManager/Operational", "severity": "info"},
    41: {"title": "Unexpected Restart (Kernel Power)", "category": "System & Startup", "channel": "System", "severity": "medium"},
    59: {"title": "BITS Transfer Job Started", "category": "Software Install", "channel": "Microsoft-Windows-Bits-Client/Operational", "severity": "medium"},
    60: {"title": "BITS Transfer Job Stopped", "category": "Software Install", "channel": "Microsoft-Windows-Bits-Client/Operational", "severity": "low"},
    104: {"title": "System Log Cleared", "category": "Audit & Policy", "channel": "System", "severity": "critical"},
    211: {"title": "PowerShell Remote Session", "category": "PowerShell & Scripts", "channel": "Microsoft-Windows-PowerShell/Operational", "severity": "medium"},
    400: {"title": "PowerShell Engine Started", "category": "PowerShell & Scripts", "channel": "Windows PowerShell", "severity": "low"},
    403: {"title": "PowerShell Engine Stopped", "category": "PowerShell & Scripts", "channel": "Windows PowerShell", "severity": "info"},
    600: {"title": "PowerShell Provider Started", "category": "PowerShell & Scripts", "channel": "Windows PowerShell", "severity": "info"},
    800: {"title": "PowerShell Pipeline Execution", "category": "PowerShell & Scripts", "channel": "Windows PowerShell", "severity": "low"},
    1000: {"title": "Application Crash", "category": "Application Errors", "channel": "Application", "severity": "medium"},
    1001: {"title": "Application Crash Detail (WER)", "category": "Application Errors", "channel": "Application", "severity": "low"},
    1002: {"title": "Application Hang", "category": "Application Errors", "channel": "Application", "severity": "low"},
    1026: {"title": ".NET Runtime Unhandled Exception", "category": "Application Errors", "channel": "Application", "severity": "medium"},
    1074: {"title": "System Shutdown / Restart Initiated", "category": "System & Startup", "channel": "System", "severity": "low"},
    1102: {"title": "Security Audit Log Cleared", "category": "Audit & Policy", "channel": "Security", "severity": "critical"},
    1149: {"title": "RDP Pre-Authentication Success", "category": "RDP & Remote Access", "channel": "Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational", "severity": "low"},
    4103: {"title": "PowerShell Module Logging", "category": "PowerShell & Scripts", "channel": "Microsoft-Windows-PowerShell/Operational", "severity": "low"},
    4104: {"title": "PowerShell Script Block Logging", "category": "PowerShell & Scripts", "channel": "Microsoft-Windows-PowerShell/Operational", "severity": "medium"},
    4616: {"title": "System Time Changed", "category": "Audit & Policy", "channel": "Security", "severity": "medium"},
    4624: {"title": "Successful Logon", "category": "Authentication", "channel": "Security", "severity": "info"},
    4625: {"title": "Failed Logon", "category": "Authentication", "channel": "Security", "severity": "medium"},
    4634: {"title": "Logoff", "category": "Authentication", "channel": "Security", "severity": "info"},
    4647: {"title": "User Initiated Logoff", "category": "Authentication", "channel": "Security", "severity": "info"},
    4648: {"title": "Logon With Explicit Credentials (RunAs)", "category": "Authentication", "channel": "Security", "severity": "medium"},
    4656: {"title": "Handle to Object Requested", "category": "File & Object Access", "channel": "Security", "severity": "low"},
    4657: {"title": "Registry Value Modified", "category": "File & Object Access", "channel": "Security", "severity": "medium"},
    4658: {"title": "Object Handle Closed", "category": "File & Object Access", "channel": "Security", "severity": "info"},
    4660: {"title": "Object Deleted", "category": "File & Object Access", "channel": "Security", "severity": "medium"},
    4661: {"title": "Handle to Object Requested (SAM)", "category": "File & Object Access", "channel": "Security", "severity": "medium"},
    4662: {"title": "Operation Performed on Directory Object", "category": "File & Object Access", "channel": "Security", "severity": "low"},
    4663: {"title": "Object Access Attempt", "category": "File & Object Access", "channel": "Security", "severity": "low"},
    4670: {"title": "Object Permissions Changed", "category": "File & Object Access", "channel": "Security", "severity": "medium"},
    4672: {"title": "Special Privileges Assigned", "category": "Privilege & Escalation", "channel": "Security", "severity": "low"},
    4673: {"title": "Privileged Service Called", "category": "Privilege & Escalation", "channel": "Security", "severity": "low"},
    4674: {"title": "Privileged Object Operation", "category": "Privilege & Escalation", "channel": "Security", "severity": "low"},
    4688: {"title": "New Process Created", "category": "Process Execution", "channel": "Security", "severity": "low"},
    4689: {"title": "Process Exited", "category": "Process Execution", "channel": "Security", "severity": "info"},
    4690: {"title": "Handle Duplication Attempt", "category": "Process Execution", "channel": "Security", "severity": "medium"},
    4697: {"title": "Service Installed in System", "category": "Privilege & Escalation", "channel": "Security", "severity": "high"},
    4698: {"title": "Scheduled Task Created", "category": "Task Scheduler", "channel": "Security", "severity": "medium"},
    4699: {"title": "Scheduled Task Deleted", "category": "Task Scheduler", "channel": "Security", "severity": "medium"},
    4702: {"title": "Scheduled Task Updated", "category": "Task Scheduler", "channel": "Security", "severity": "medium"},
    4719: {"title": "System Audit Policy Changed", "category": "Audit & Policy", "channel": "Security", "severity": "high"},
    4720: {"title": "User Account Created", "category": "Account Management", "channel": "Security", "severity": "medium"},
    4722: {"title": "User Account Enabled", "category": "Account Management", "channel": "Security", "severity": "medium"},
    4723: {"title": "Password Change Attempted", "category": "Account Management", "channel": "Security", "severity": "medium"},  # additive (rule-used; not in legacy catalog)
    4724: {"title": "Password Reset By Admin", "category": "Account Management", "channel": "Security", "severity": "medium"},
    4725: {"title": "User Account Disabled", "category": "Account Management", "channel": "Security", "severity": "low"},
    4726: {"title": "User Account Deleted", "category": "Account Management", "channel": "Security", "severity": "medium"},
    4728: {"title": "User Added to Global Security Group", "category": "Account Management", "channel": "Security", "severity": "high"},
    4732: {"title": "User Added to Local Security Group", "category": "Account Management", "channel": "Security", "severity": "high"},
    4738: {"title": "User Account Changed", "category": "Account Management", "channel": "Security", "severity": "low"},
    4740: {"title": "Account Locked Out", "category": "Account Management", "channel": "Security", "severity": "high"},
    4756: {"title": "User Added to Universal Security Group", "category": "Account Management", "channel": "Security", "severity": "high"},  # additive (rule-used; not in legacy catalog)
    4767: {"title": "Account Unlocked", "category": "Account Management", "channel": "Security", "severity": "low"},
    4768: {"title": "Kerberos TGT Requested", "category": "Authentication", "channel": "Security", "severity": "info"},
    4769: {"title": "Kerberos Service Ticket Requested", "category": "Authentication", "channel": "Security", "severity": "info"},
    4771: {"title": "Kerberos Pre-Auth Failed", "category": "Authentication", "channel": "Security", "severity": "medium"},
    4776: {"title": "NTLM Authentication Attempted", "category": "Authentication", "channel": "Security", "severity": "low"},
    4778: {"title": "RDP Session Reconnected", "category": "Authentication", "channel": "Security", "severity": "low"},
    4779: {"title": "RDP Session Disconnected", "category": "Authentication", "channel": "Security", "severity": "info"},
    4800: {"title": "Workstation Locked", "category": "Authentication", "channel": "Security", "severity": "info"},
    4801: {"title": "Workstation Unlocked", "category": "Authentication", "channel": "Security", "severity": "info"},
    4886: {"title": "Certificate Requested", "category": "Certificate Services", "channel": "Security", "severity": "low"},
    4887: {"title": "Certificate Issued", "category": "Certificate Services", "channel": "Security", "severity": "low"},
    4902: {"title": "Per-User Audit Policy Table Created", "category": "Audit & Policy", "channel": "Security", "severity": "low"},
    4907: {"title": "Object Auditing Settings Changed", "category": "Audit & Policy", "channel": "Security", "severity": "medium"},
    4946: {"title": "Firewall Rule Added", "category": "Firewall & Network", "channel": "Security", "severity": "medium"},
    4948: {"title": "Firewall Rule Deleted", "category": "Firewall & Network", "channel": "Security", "severity": "medium"},
    4957: {"title": "Firewall Rule Not Applied", "category": "Firewall & Network", "channel": "Security", "severity": "low"},
    4985: {"title": "Transaction State Changed", "category": "File & Object Access", "channel": "Security", "severity": "info"},
    5140: {"title": "Network Share Accessed", "category": "Network Share", "channel": "Security", "severity": "low"},
    5142: {"title": "Network Share Created", "category": "Network Share", "channel": "Security", "severity": "medium"},
    5145: {"title": "Network Share Object Access Check", "category": "Network Share", "channel": "Security", "severity": "info"},
    5152: {"title": "Network Packet Blocked (WFP)", "category": "Firewall & Network", "channel": "Security", "severity": "low"},
    5154: {"title": "Application Listening on Port", "category": "Firewall & Network", "channel": "Security", "severity": "medium"},
    5156: {"title": "Network Connection Allowed (WFP)", "category": "Firewall & Network", "channel": "Security", "severity": "info"},
    5157: {"title": "Network Connection Blocked (WFP)", "category": "Firewall & Network", "channel": "Security", "severity": "medium"},
    5158: {"title": "Application Bound to Local Port", "category": "Firewall & Network", "channel": "Security", "severity": "info"},
    6005: {"title": "Event Log Service Started", "category": "System & Startup", "channel": "System", "severity": "info"},
    6006: {"title": "Event Log Service Stopped", "category": "System & Startup", "channel": "System", "severity": "info"},
    6008: {"title": "Unexpected Shutdown", "category": "System & Startup", "channel": "System", "severity": "medium"},
    6013: {"title": "System Uptime Recorded", "category": "System & Startup", "channel": "System", "severity": "info"},
    6416: {"title": "New External Device Recognized", "category": "Removable Media", "channel": "Security", "severity": "medium"},
    7001: {"title": "Service Failed to Start (Dependency)", "category": "Services", "channel": "System", "severity": "medium"},
    7009: {"title": "Service Connection Timeout", "category": "Services", "channel": "System", "severity": "medium"},
    7022: {"title": "Service Hung During Startup", "category": "Services", "channel": "System", "severity": "medium"},
    7023: {"title": "Service Terminated with Error", "category": "Services", "channel": "System", "severity": "medium"},
    7026: {"title": "Boot Driver Failed to Load", "category": "Services", "channel": "System", "severity": "high"},
    7031: {"title": "Service Crashed and Will Restart", "category": "Services", "channel": "System", "severity": "medium"},
    7034: {"title": "Service Terminated Unexpectedly", "category": "Services", "channel": "System", "severity": "medium"},
    7036: {"title": "Service State Changed", "category": "Services", "channel": "System", "severity": "info"},
    7040: {"title": "Service Start Type Changed", "category": "Services", "channel": "System", "severity": "medium"},
    7045: {"title": "New Service Installed", "category": "Services", "channel": "System", "severity": "high"},
    10016: {"title": "DCOM Permission Error", "category": "Application Errors", "channel": "System", "severity": "low"},
    11707: {"title": "Application Installation Completed", "category": "Software Install", "channel": "Application", "severity": "low"},
    11708: {"title": "Application Installation Failed", "category": "Software Install", "channel": "Application", "severity": "medium"},
    11724: {"title": "Application Removed", "category": "Software Install", "channel": "Application", "severity": "low"},
    20001: {"title": "Device Driver Installed (PnP)", "category": "Removable Media", "channel": "System", "severity": "low"},
    40961: {"title": "PowerShell Console Hosting Started", "category": "PowerShell & Scripts", "channel": "Microsoft-Windows-PowerShell/Operational", "severity": "info"},
    40962: {"title": "PowerShell Console Hosting Stopped", "category": "PowerShell & Scripts", "channel": "Microsoft-Windows-PowerShell/Operational", "severity": "info"},
    53504: {"title": "PowerShell Named Pipe IPC", "category": "PowerShell & Scripts", "channel": "Microsoft-Windows-PowerShell/Operational", "severity": "low"},
}


def get_event_info(event_id: int) -> EventInfo:
    """Return catalog metadata for a Windows EventID, mirroring index.html's
    getEventInfo(): known IDs come from the dictionary; unknown IDs fall back to
    the same range-based heuristics."""
    if event_id in EVENT_DICTIONARY:
        return EVENT_DICTIONARY[event_id]

    category = "Unknown"
    channel = "Unknown"
    if 4608 <= event_id <= 4999:
        category, channel = "Security", "Security"
    elif 7000 <= event_id <= 7099:
        category, channel = "Services", "System"
    elif 6000 <= event_id <= 6020:
        category, channel = "System & Startup", "System"
    elif 1000 <= event_id <= 1999:
        category, channel = "Application", "Application"
    elif 5140 <= event_id <= 5200:
        category, channel = "Network Share", "Security"

    return {
        "title": f"EventID {event_id}",
        "category": category,
        "channel": channel,
        "severity": "info",
    }
