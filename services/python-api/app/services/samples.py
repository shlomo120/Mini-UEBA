"""Built-in sample payloads per connector type.

Used by the admin "sample payload preview" and to pre-fill the "test event" box,
so onboarding a source doesn't start from a blank page. These mirror the fixtures
in sample-data/.
"""
from __future__ import annotations

SAMPLE_PAYLOADS = {
    "webhook": (
        '{\n'
        '  "timestamp": "2026-07-21T22:16:00Z",\n'
        '  "severity": "high",\n'
        '  "rule": "EDR: Suspicious PowerShell",\n'
        '  "hostname": "WIN10-FIN-042",\n'
        '  "username": "jsmith",\n'
        '  "source_ip": "203.0.113.44",\n'
        '  "alert_id": "edr-99182"\n'
        '}'
    ),
    "syslog": (
        "<34>1 2026-07-21T22:14:15.003Z fw01.corp.local sshd 4821 ID47 - "
        "Failed password for invalid user admin from 203.0.113.44 port 51873 ssh2"
    ),
    "snmp": (
        '{\n'
        '  "version": "2c", "community": "public",\n'
        '  "trap_oid": "1.3.6.1.6.3.1.1.5.3",\n'
        '  "enterprise_oid": "1.3.6.1.4.1.9.9.41.2",\n'
        '  "agent_addr": "10.0.0.9", "agent_hostname": "switch-core-01",\n'
        '  "received_at": "2026-07-21T22:17:30Z",\n'
        '  "varbinds": [{"oid": "1.3.6.1.2.1.2.2.1.8.1", "value": "interface GigabitEthernet0/1 is down"}]\n'
        '}'
    ),
    "file_import": (
        '<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">\n'
        '  <System><EventID>4625</EventID>\n'
        '    <TimeCreated SystemTime="2026-07-21T22:10:01.0Z"/>\n'
        '    <Channel>Security</Channel><Computer>WIN10-FIN-042</Computer></System>\n'
        '  <EventData><Data Name="TargetUserName">jsmith</Data>\n'
        '    <Data Name="IpAddress">203.0.113.44</Data>\n'
        '    <Data Name="LogonType">3</Data></EventData>\n'
        '</Event>'
    ),
    "windows_wec": (
        '<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">\n'
        '  <System><EventID>4624</EventID>\n'
        '    <TimeCreated SystemTime="2026-07-21T22:12:10.0Z"/>\n'
        '    <Channel>Security</Channel><Computer>WIN10-FIN-042</Computer></System>\n'
        '  <EventData><Data Name="TargetUserName">jsmith</Data>\n'
        '    <Data Name="LogonType">3</Data></EventData>\n'
        '</Event>'
    ),
    "sysmon": (
        '<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">\n'
        '  <System><Provider Name="Microsoft-Windows-Sysmon"/><EventID>1</EventID>\n'
        '    <TimeCreated SystemTime="2026-07-21T22:22:00.0Z"/>\n'
        '    <Channel>Microsoft-Windows-Sysmon/Operational</Channel><Computer>WIN10-FIN-042</Computer></System>\n'
        '  <EventData><Data Name="Image">C:\\Windows\\System32\\cmd.exe</Data>\n'
        '    <Data Name="CommandLine">cmd /c whoami</Data><Data Name="User">CORP\\jsmith</Data></EventData>\n'
        '</Event>'
    ),
}


def sample_for(source_type: str) -> str:
    return SAMPLE_PAYLOADS.get(source_type, SAMPLE_PAYLOADS["webhook"])
