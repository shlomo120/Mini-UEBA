<?php
/** @var ?array $connector @var string $id @var string $type @var string $sample @var string $csrf */
$c = $connector ?? [];
$action = $id === 'new' ? '/connectors/new' : '/connectors/' . rawurlencode($id) . '/save';
$types = ['webhook' => 'Webhook', 'syslog' => 'Syslog', 'file_upload' => 'Windows / File import',
          'snmp' => 'SNMP trap', 'windows_wec' => 'Windows WEC (forwarded)', 'sysmon' => 'Sysmon (future)'];
$cur = $c['source_type'] ?? $type;
?>
<a href="/connectors" class="muted small">← Connectors</a>

<div class="grid-2">
  <form class="card form" method="post" action="<?= e($action) ?>">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <h3><?= $id === 'new' ? 'New connector' : 'Edit connector' ?></h3>

    <label>Source type
      <select name="source_type" onchange="location.href='/connectors/new?type='+this.value" <?= $id === 'new' ? '' : 'disabled' ?>>
        <?php foreach ($types as $k => $label): ?><option value="<?= $k ?>" <?= $cur === $k ? 'selected' : '' ?>><?= e($label) ?></option><?php endforeach; ?>
      </select>
    </label>
    <?php if ($id !== 'new'): ?><input type="hidden" name="source_type" value="<?= e($cur) ?>"><?php endif; ?>

    <label>Name (unique)<input name="name" required value="<?= e($c['name'] ?? '') ?>" placeholder="prod-fw-syslog"></label>
    <label>Display label<input name="label" value="<?= e($c['label'] ?? '') ?>" placeholder="Production firewall"></label>
    <label>Source tags (comma-sep)<input name="tags" value="<?= e(is_array($c['tags'] ?? null) ? implode(',', $c['tags']) : '') ?>" placeholder="prod,network"></label>
    <label>Parser profile id (optional)<input name="parser_profile_id" value="<?= e($c['parser_profile_id'] ?? '') ?>"></label>

    <?= \App\Core\View::partial('partials/connector_type_fields', ['type' => $cur, 'c' => $c]) ?>

    <label>Config (JSON)<textarea name="config" rows="3" class="mono"><?= e(is_array($c['config'] ?? null) ? json_encode($c['config']) : '{}') ?></textarea></label>
    <label class="chk"><input type="checkbox" name="enabled" value="1" <?= !isset($c['enabled']) || $c['enabled'] ? 'checked' : '' ?>> Enabled</label>

    <div class="form-actions">
      <button class="btn" type="submit">Save connector</button>
      <a class="btn ghost" href="/connectors">Cancel</a>
    </div>
  </form>

  <section class="card">
    <h3>Test event <span class="muted small">— preview normalization, nothing is stored</span></h3>
    <textarea id="test-payload" rows="8" class="mono"><?= e($sample) ?></textarea>
    <div class="form-actions">
      <button class="btn" type="button" onclick="UEBA.testEvent('<?= e($cur) ?>')">Run test event</button>
      <button class="btn ghost" type="button" onclick="UEBA.loadSample('<?= e($cur) ?>')">Reset sample</button>
    </div>
    <div id="test-result" class="test-result"></div>
  </section>
</div>
