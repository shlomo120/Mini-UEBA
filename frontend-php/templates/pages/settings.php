<?php
/** Detection settings. @var array $rules @var array $schema @var string $csrf @var bool $saved @var ?string $error */
$schema = $schema ?? [];
$codes = array_map(static fn($r) => $r['rule_code'], $rules);
$paramKeys = array_map(static fn($f) => $f['key'], $schema);
?>
<div class="muted small" style="margin-bottom:12px">
  Detection rules ported from the original Mini UEBA (A1&ndash;R1). Edits are per-tenant and applied by the detection worker on its next cycle.
  Extra settings below are <b>schema-driven</b> — new tunables render automatically.
</div>
<?php if ($saved): ?><div class="pill status-ok" style="margin-bottom:12px">Settings saved — worker will apply on next cycle.</div><?php endif; ?>
<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<form method="post" action="/settings/save">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
  <input type="hidden" name="rule_codes" value="<?= e(implode(',', $codes)) ?>">
  <input type="hidden" name="param_keys" value="<?= e(implode(',', $paramKeys)) ?>">
  <table class="tbl">
    <thead><tr>
      <th>Code</th><th>Rule</th><th>Category</th><th>Severity</th><th>Threshold</th><th>Window (min)</th>
      <?php foreach ($schema as $f): ?><th title="<?= e($f['help'] ?? '') ?>"><?= e($f['label']) ?></th><?php endforeach; ?>
      <th>Enabled</th><th></th>
    </tr></thead>
    <tbody>
    <?php foreach ($rules as $rrow): $c = $rrow['rule_code']; $params = $rrow['params'] ?? []; ?>
      <tr>
        <td class="mono"><b><?= e($c) ?></b></td>
        <td><?= e($rrow['rule_name'] ?? '') ?></td>
        <td class="muted small"><?= e($rrow['category'] ?? '') ?></td>
        <td><?= severity_pill($rrow['severity'] ?? '') ?></td>
        <td><input name="threshold[<?= e($c) ?>]" type="number" min="1" style="width:78px"
              value="<?= e($rrow['threshold'] === null ? '' : (string) $rrow['threshold']) ?>"
              <?= $rrow['threshold'] === null ? 'placeholder="n/a"' : '' ?>></td>
        <td><input name="window[<?= e($c) ?>]" type="number" min="0" style="width:78px"
              value="<?= e($rrow['window_minutes'] === null ? '' : (string) $rrow['window_minutes']) ?>"
              <?= $rrow['window_minutes'] === null ? 'placeholder="n/a"' : '' ?>></td>
        <?php foreach ($schema as $f): $k = $f['key']; $val = $params[$k] ?? ($f['default'] ?? ''); $nm = 'p_' . e($k) . '[' . e($c) . ']'; ?>
          <td>
            <?php if ($f['type'] === 'bool'): ?>
              <input type="checkbox" name="<?= $nm ?>" value="1" <?= !empty($val) ? 'checked' : '' ?>>
            <?php elseif ($f['type'] === 'enum'): ?>
              <select name="<?= $nm ?>"><?php foreach (($f['options'] ?? []) as $opt): ?><option value="<?= e($opt) ?>" <?= (string) $val === (string) $opt ? 'selected' : '' ?>><?= e($opt) ?></option><?php endforeach; ?></select>
            <?php else: ?>
              <input type="number" name="<?= $nm ?>" style="width:78px"
                     <?= isset($f['min']) ? 'min="' . e($f['min']) . '"' : '' ?>
                     <?= isset($f['max']) ? 'max="' . e($f['max']) . '"' : '' ?>
                     <?= isset($f['step']) ? 'step="' . e($f['step']) . '"' : '' ?>
                     value="<?= e((string) $val) ?>">
            <?php endif; ?>
          </td>
        <?php endforeach; ?>
        <td><input type="checkbox" name="enabled[<?= e($c) ?>]" value="1" <?= !empty($rrow['enabled']) ? 'checked' : '' ?>></td>
        <td class="rowactions">
          <?= !empty($rrow['overridden']) ? '<span class="chip">custom</span>' : '<span class="muted small">default</span>' ?>
          <button class="btn xs" type="button" title="Edit this rule (incl. rule-specific settings)" onclick="UEBA.editRule('<?= e($c) ?>')">⚙ Edit</button>
        </td>
      </tr>
    <?php endforeach; ?>
    </tbody>
  </table>
  <div class="form-actions"><button class="btn primary" type="submit">Save all settings</button></div>
</form>

<script type="application/json" id="rules-data" data-csrf="<?= e($csrf) ?>"><?= json_encode($rules) ?></script>
