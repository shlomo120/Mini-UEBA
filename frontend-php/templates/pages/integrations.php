<?php
/** Phase 1 — Integrations / Data Sources overview & onboarding help. @var array $counts */
$counts = $counts ?? [];
$methods = [
  ['syslog', 'Syslog', 'push · collector (UDP/TCP :5514)', '/integrations/syslog',
   'Linux servers, NAS/Synology, firewalls, switches, printers, UPS.',
   'Destination host:port to set on the device; protocol (UDP/TCP); optional source IP/CIDR allow-list.'],
  ['snmp', 'SNMP trap', 'push · trap/inform receiver (UDP :1620)', '/integrations/snmp',
   'Network/security appliances, printers, UPS, storage arrays.',
   'SNMP version; v2c community OR v3 username + auth/privacy protocols & secret refs; trap target host:port.'],
  ['windows_wec', 'Windows Event Forwarding (WEC)', 'proxy/collector · forwarded EVTX (staged)', '/integrations/wec',
   'Windows servers & workstations (Security/System/PowerShell/Sysmon).',
   'WEF subscription on the Windows side; platform-side subscription name & channels. File-import path available today.'],
  ['webhook', 'Webhook / API alert', 'push · authenticated HTTP endpoint', '/integrations/webhook',
   'External SaaS, EDR, cloud & security tools that can call a URL.',
   'Endpoint URL + API key/secret; optional source label and allow-list.'],
  ['file_upload', 'File import', 'manual · analyst upload', '/imports',
   'One-off exports (EVTX XML, CLIXML, JSON, CSV, syslog).',
   'Just the file — format is auto-detected on upload.'],
];
?>
<div class="muted small" style="margin-bottom:12px">
  How systems report into the platform, and how to onboard each one. Monitoring &amp; investigation views stay separate from this admin area.
</div>

<section class="card">
  <h3>How data reaches the platform</h3>
  <div class="flow-diagram mono small">
    Windows → <b>WEC</b> ┐<br>
    Linux / NAS / appliances → <b>Syslog</b> ┤<br>
    Appliances / printers / UPS → <b>SNMP trap</b> ┼─▶ <b>collectors / ingest</b> ─▶ normalize (canonical event) ─▶ <b>ClickHouse</b> ─▶ detection worker ─▶ <b>Dashboard / Alerts / Events / Correlation</b><br>
    SaaS / EDR / security tools → <b>Webhook</b> ┤<br>
    One-off exports → <b>File import</b> ┘
  </div>
  <p class="muted small">Every method converges on the same normalization + detection path, so all sources appear in one investigation view regardless of origin.</p>
</section>

<table class="tbl">
  <thead><tr><th>Method</th><th>Delivery</th><th>Typical systems</th><th>What you need to onboard</th><th># configured</th><th></th></tr></thead>
  <tbody>
  <?php foreach ($methods as [$type, $label, $delivery, $link, $systems, $need]): ?>
    <tr>
      <td><b><?= e($label) ?></b></td>
      <td><span class="chip"><?= e($delivery) ?></span></td>
      <td class="muted small"><?= e($systems) ?></td>
      <td class="muted small"><?= e($need) ?></td>
      <td class="mono"><?= e((string) ($counts[$type] ?? 0)) ?></td>
      <td><a class="btn xs" href="<?= e($link) ?>">Manage →</a></td>
    </tr>
  <?php endforeach; ?>
  </tbody>
</table>

<div class="grid-2">
  <?= \App\Core\View::partial('partials/setup_instructions', ['type' => 'syslog', 'ctx' => []]) ?>
  <?= \App\Core\View::partial('partials/setup_instructions', ['type' => 'webhook', 'ctx' => []]) ?>
</div>
<p class="muted small">Examples: Windows Server → WEC · Linux → Syslog · Synology/appliance → Syslog or SNMP · external SaaS/security tool → Webhook.</p>
