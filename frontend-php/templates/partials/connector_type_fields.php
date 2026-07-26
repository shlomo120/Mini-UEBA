<?php
/**
 * Per-type connector fields. Inputs named cfg_* are merged into the connector's
 * `config` JSON by AdminController::connectorSave (no schema migration needed —
 * config is JSONB). Secrets are stored as *references* only.
 * @var string $type  @var array $c
 */
$cfg = is_array($c['config'] ?? null) ? $c['config'] : [];
$cv = static fn(string $k, $d = '') => e((string) ($cfg[$k] ?? $d));
?>

<?php if ($type === 'syslog'): ?>
  <label>Protocol
    <select name="cfg_protocol">
      <?php foreach (['udp' => 'UDP', 'tcp' => 'TCP', 'both' => 'UDP + TCP'] as $k => $l): ?>
        <option value="<?= $k ?>" <?= ($cfg['protocol'] ?? 'udp') === $k ? 'selected' : '' ?>><?= $l ?></option>
      <?php endforeach; ?>
    </select></label>
  <label>Listener port<input name="cfg_port" type="number" value="<?= $cv('port', '5514') ?>"></label>
  <label>Allowed source IPs / CIDRs (comma-sep, optional)<input name="cfg_allowed_cidrs" value="<?= $cv('allowed_cidrs') ?>" placeholder="10.0.0.0/8, 192.168.1.5"></label>
  <p class="hint">Devices must send to the collector at the port above. Leave allow-list empty to accept from any source.</p>

<?php elseif ($type === 'snmp'): ?>
  <label>SNMP version
    <select name="cfg_version" onchange="document.getElementById('snmp-v3').style.display=(this.value==='v3'?'block':'none');document.getElementById('snmp-v2c').style.display=(this.value==='v2c'?'block':'none')">
      <?php foreach (['v2c' => 'v2c (community)', 'v3' => 'v3 (user-based)'] as $k => $l): ?>
        <option value="<?= $k ?>" <?= ($cfg['version'] ?? 'v2c') === $k ? 'selected' : '' ?>><?= $l ?></option>
      <?php endforeach; ?>
    </select></label>
  <label>Trap listener port<input name="cfg_port" type="number" value="<?= $cv('port', '1620') ?>"></label>
  <div id="snmp-v2c" style="display:<?= ($cfg['version'] ?? 'v2c') === 'v2c' ? 'block' : 'none' ?>">
    <label>Community secret ref<input name="cfg_community_ref" value="<?= $cv('community_ref') ?>" placeholder="vault://snmp/community"></label>
  </div>
  <div id="snmp-v3" style="display:<?= ($cfg['version'] ?? '') === 'v3' ? 'block' : 'none' ?>">
    <label>Security level
      <select name="cfg_security_level">
        <?php foreach (['noAuthNoPriv', 'authNoPriv', 'authPriv'] as $lv): ?>
          <option value="<?= $lv ?>" <?= ($cfg['security_level'] ?? 'authPriv') === $lv ? 'selected' : '' ?>><?= $lv ?></option>
        <?php endforeach; ?>
      </select></label>
    <label>Username<input name="cfg_username" value="<?= $cv('username') ?>"></label>
    <label>Auth protocol
      <select name="cfg_auth_protocol">
        <?php foreach (['SHA', 'SHA256', 'SHA512', 'MD5'] as $ap): ?>
          <option value="<?= $ap ?>" <?= ($cfg['auth_protocol'] ?? 'SHA') === $ap ? 'selected' : '' ?>><?= $ap ?></option>
        <?php endforeach; ?>
      </select></label>
    <label>Auth secret ref<input name="cfg_auth_secret_ref" value="<?= $cv('auth_secret_ref') ?>" placeholder="vault://snmp/auth"></label>
    <label>Privacy protocol
      <select name="cfg_priv_protocol">
        <?php foreach (['AES', 'AES192', 'AES256', 'DES'] as $pp): ?>
          <option value="<?= $pp ?>" <?= ($cfg['priv_protocol'] ?? 'AES') === $pp ? 'selected' : '' ?>><?= $pp ?></option>
        <?php endforeach; ?>
      </select></label>
    <label>Privacy secret ref<input name="cfg_priv_secret_ref" value="<?= $cv('priv_secret_ref') ?>" placeholder="vault://snmp/priv"></label>
    <label>Context name (optional)<input name="cfg_context" value="<?= $cv('context') ?>"></label>
  </div>
  <p class="hint">Trap/inform receiver. Secrets are stored as references only; the raw values live in your vault.</p>

<?php elseif ($type === 'windows_wec'): ?>
  <label>WEC subscription name<input name="cfg_subscription" value="<?= $cv('subscription') ?>" placeholder="UEBA-Security"></label>
  <label>Channels (comma-sep)<input name="cfg_channels" value="<?= $cv('channels') ?>" placeholder="Security, System, Microsoft-Windows-Sysmon/Operational"></label>
  <label>Collector host (informational)<input name="cfg_collector_host" value="<?= $cv('collector_host') ?>" placeholder="wec01.corp.local"></label>
  <p class="hint">Phase 1: upload forwarded EVTX on File imports. Phase 2 (roadmap): direct WEC collector. See the setup guide on the WEC integration page.</p>

<?php elseif ($type === 'webhook'): ?>
  <label>Endpoint secret ref<input name="secret_ref" value="<?= e($c['secret_ref'] ?? '') ?>" placeholder="vault://webhook/key">
    <span class="muted small">Reference into the secret store — the raw key is never stored here.</span></label>
  <label>Rate limit (events/min)<input name="rate_limit_per_min" type="number" value="<?= e((string) ($c['rate_limit_per_min'] ?? '')) ?>" placeholder="600"></label>
  <label>Source label (optional)<input name="cfg_source_label" value="<?= $cv('source_label') ?>" placeholder="crowdstrike-prod"></label>
  <p class="hint">External tools POST to <code>/api/v1/ingest/webhook</code> with <code>Authorization: Bearer &lt;key&gt;</code>. Rate limiting + replay-safe dedup are server-side.</p>

<?php elseif ($type === 'file_upload'): ?>
  <p class="hint">Windows / file import. Upload EVTX XML, CLIXML, JSON, or CSV on the <a href="/imports">File imports</a> page. This connector records source metadata for those imports.</p>
<?php endif; ?>
