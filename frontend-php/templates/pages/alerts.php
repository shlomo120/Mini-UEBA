<?php
/** @var array $alerts @var array $filters @var ?string $error @var string $include_muted @var bool $isAdmin */
?>
<div class="toolbar">
  <form class="filterbar" method="get" action="/alerts">
    <select name="severity" onchange="this.form.submit()">
      <option value="">All severities</option>
      <?php foreach (['Critical', 'High', 'Medium', 'Low'] as $s): ?>
        <option value="<?= $s ?>" <?= ($filters['severity'] ?? '') === $s ? 'selected' : '' ?>><?= $s ?></option>
      <?php endforeach; ?>
    </select>
    <input name="rule" placeholder="Rule code (e.g. A1)" value="<?= e($filters['rule'] ?? '') ?>">
    <?php if ($include_muted): ?><input type="hidden" name="include_muted" value="1"><?php endif; ?>
    <button class="btn" type="submit">Filter</button>
  </form>
  <div class="toolbar-right">
    <label class="inline-lbl"><input type="checkbox" onchange="UEBA.toggleMuted(this.checked)" <?= $include_muted ? 'checked' : '' ?>> Show muted</label>
    <button class="btn ghost" type="button" onclick="UEBA.exportTable('alerts-tbl','alerts.csv')">Export CSV</button>
  </div>
</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<?php include TEMPLATE_PATH . '/partials/bulk_bar.php'; ?>

<table class="tbl expandable selectable" id="alerts-tbl" data-live="alerts" data-kind="alerts">
  <thead><tr>
    <th class="selcell"><input type="checkbox" class="select-all" aria-label="select all" onclick="UEBA.toggleSelectAll(this)"></th>
    <th>Severity</th><th>Rule</th><th>Primary entity</th><th>Confidence</th>
    <th>Sources</th><th>Last seen</th><th>Evidence</th><th class="rowactions">Actions</th>
  </tr></thead>
  <tbody><?php include TEMPLATE_PATH . '/partials/alerts_rows.php'; ?></tbody>
</table>
