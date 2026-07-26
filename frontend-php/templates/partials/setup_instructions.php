<?php
/**
 * Reusable per-integration setup guidance (Phase 5). $type selects the block.
 * Kept as static, operational copy — no external calls. $ctx may carry
 * live values (listener host/port, webhook path) to make instructions concrete.
 * @var string $type  @var array $ctx
 */
$ctx = $ctx ?? [];
$host = e($ctx['listen_host'] ?? 'ueba.your-domain.local');
$blocks = [
  'syslog' => [
    'title' => 'Syslog onboarding',
    'method' => 'push · collector (UDP/TCP :5514)',
    'body' => '<p>Point Linux servers, NAS/Synology, and network/security appliances at the syslog collector. RFC3164 and RFC5424 are both parsed; structured-data is preserved.</p>
      <p><b>Destination to configure on the device:</b> <code>' . $host . ':5514</code> (UDP or TCP).</p>
      <p class="muted small">Linux (rsyslog) — append to <code>/etc/rsyslog.conf</code>:</p>
      <pre class="raw">*.*  @' . $host . ':5514      # UDP\n*.*  @@' . $host . ':5514     # TCP</pre>
      <p class="muted small">syslog-ng:</p>
      <pre class="raw">destination d_ueba { network("' . $host . '" transport("udp") port(5514)); };\nlog { source(s_src); destination(d_ueba); };</pre>
      <p class="muted small">Synology: Control Panel → Log Center → Log Sending → enable, server <code>' . $host . '</code>, port 5514.</p>',
  ],
  'snmp' => [
    'title' => 'SNMP trap onboarding',
    'method' => 'push · trap/inform receiver (UDP :1620)',
    'body' => '<p>Configure appliances/printers/UPS/switches to send SNMP <b>traps</b> (or informs) to the platform. SNMPv2c uses a community string; <b>SNMPv3</b> adds per-user auth + privacy.</p>
      <p><b>Trap destination:</b> <code>' . $host . ':1620</code> (UDP).</p>
      <p class="muted small">SNMPv3 requires a username, auth protocol/secret and (for authPriv) a privacy protocol/secret. Store the secrets in your vault and reference them here — the platform keeps only the reference.</p>
      <p class="muted small">The collector decodes traps and the <code>snmp_trap_v2c</code> parser maps OIDs/varbinds; inferred severity comes from well-known trap OIDs and varbind keywords.</p>',
  ],
  'windows_wec' => [
    'title' => 'Windows Event Forwarding (WEC) onboarding',
    'method' => 'proxy/collector · forwarded EVTX (staged)',
    'body' => '<p>Two distinct things to configure — keep them separate:</p>
      <ol>
        <li><b>Windows sources</b> (the forwarding side): set a Group Policy WEF subscription so servers/workstations forward Security/System/PowerShell/Sysmon logs to a Windows Event Collector. Prereqs: WinRM enabled, the collector reachable, and the forwarding machine accounts trusted by the subscription.</li>
        <li><b>Platform-side integration</b> (this page): register the WEC source and its subscription name so forwarded events are attributed and scoped. Set the LogName(s) in the connector Config JSON, e.g. <code>{"subscription":"UEBA-Security","channels":["Security","Microsoft-Windows-Sysmon/Operational"]}</code>.</li>
      </ol>
      <p><b>Phase 1 (available today):</b> export forwarded EVTX as XML and upload on <a href="/imports">File imports</a> — parsed by the same channel-aware Windows parser. <b>Phase 2 (roadmap):</b> a direct WEC collector will push events automatically; its health will appear on this page.</p>
      <p class="muted small">Windows admin steps: <code>wecutil qc</code> on the collector; create a source-initiated subscription; on sources set <code>Computer Configuration → Policies → Windows Settings → Event Forwarding → target Subscription Manager = Server=http://COLLECTOR:5985/wsman/...</code>.</p>',
  ],
  'webhook' => [
    'title' => 'Webhook / API alert onboarding',
    'method' => 'push · authenticated HTTP endpoint',
    'body' => '<p>External SaaS / EDR / security tools POST JSON alerts to the platform. Best for tools that can call a URL with a key.</p>
      <p><b>Endpoint:</b> <code>POST https://' . $host . '/api/v1/ingest/webhook</code></p>
      <p><b>Auth:</b> <code>Authorization: Bearer &lt;your-api-key&gt;</code> (or <code>X-API-Key</code>). Rate limiting + replay-safe dedup are handled server-side.</p>
      <p class="muted small">Sample payload (flexible field names are mapped automatically):</p>
      <pre class="raw">{\n  "timestamp": "2026-07-21T22:16:00Z", "severity": "high",\n  "rule": "EDR: Suspicious PowerShell", "hostname": "WIN10-FIN-042",\n  "username": "jsmith", "source_ip": "203.0.113.44", "alert_id": "edr-99182"\n}</pre>',
  ],
  'file_upload' => [
    'title' => 'File import',
    'method' => 'pull/manual · analyst upload',
    'body' => '<p>The day-one workflow: drop a log file and start investigating immediately. Accepts EVTX XML, PowerShell CLIXML, JSON/JSONL, CSV, and syslog text.</p>
      <p>Upload on <a href="/imports">File imports</a>; import history shows parse results and errors, and failed jobs retain their raw payload for reprocessing.</p>',
  ],
];
$b = $blocks[$type] ?? null;
if (!$b) { return; }
?>
<section class="card">
  <h3><?= e($b['title']) ?> <span class="chip"><?= e($b['method']) ?></span></h3>
  <div class="setup-body"><?= $b['body'] ?></div>
</section>
