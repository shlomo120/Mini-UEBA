<?php
/** @var array $events @var array $facets @var array $filters @var ?string $error
 *  @var string $include_muted @var bool $isAdmin */
$cats = $facets['categories'] ?? [];
$srcs = $facets['source_types'] ?? [];
$chans = $facets['channels'] ?? [];
?>
<div class="toolbar">
  <form class="filterbar" method="get" action="/events">
    <input name="q" placeholder="Search host / user / IP / message…" value="<?= e($filters['q'] ?? '') ?>">
    <select name="category" onchange="this.form.submit()">
      <option value="">All categories</option>
      <?php foreach ($cats as $c): ?><option value="<?= e($c['v']) ?>" <?= ($filters['category'] ?? '') === $c['v'] ? 'selected' : '' ?>><?= e($c['v']) ?> (<?= e((string) $c['c']) ?>)</option><?php endforeach; ?>
    </select>
    <select name="source_type" onchange="this.form.submit()">
      <option value="">All sources</option>
      <?php foreach ($srcs as $s): ?><option value="<?= e($s['v']) ?>" <?= ($filters['source_type'] ?? '') === $s['v'] ? 'selected' : '' ?>><?= e(source_label($s['v'])) ?></option><?php endforeach; ?>
    </select>
    <select name="channel" onchange="this.form.submit()">
      <option value="">All channels</option>
      <?php foreach ($chans as $c): ?><option value="<?= e($c['v']) ?>" <?= ($filters['channel'] ?? '') === $c['v'] ? 'selected' : '' ?>><?= e($c['v']) ?></option><?php endforeach; ?>
    </select>
    <?php if ($include_muted): ?><input type="hidden" name="include_muted" value="1"><?php endif; ?>
    <button class="btn" type="submit">Filter</button>
  </form>
  <div class="toolbar-right">
    <label class="inline-lbl"><input type="checkbox" onchange="UEBA.toggleFlagged(this.checked)" <?= !empty($_GET['flagged']) ? 'checked' : '' ?>> Incidents only</label>
    <label class="inline-lbl"><input type="checkbox" onchange="UEBA.toggleMuted(this.checked)" <?= $include_muted ? 'checked' : '' ?>> Show muted</label>
    <button class="btn ghost" type="button" onclick="UEBA.exportTable('events-tbl','events.csv')">Export CSV</button>
  </div>
</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<?php include TEMPLATE_PATH . '/partials/bulk_bar.php'; ?>

<table class="tbl expandable selectable" id="events-tbl" data-live="events" data-kind="events">
  <thead><tr>
    <th class="selcell"><input type="checkbox" class="select-all" aria-label="select all" onclick="UEBA.toggleSelectAll(this)"></th>
    <th>Time</th><th>Sev</th><th>Event</th><th>Category</th><th>Host</th><th>User</th><th>Src IP</th><th>Source</th><th class="rowactions">Actions</th>
  </tr></thead>
  <tbody><?php include TEMPLATE_PATH . '/partials/events_rows.php'; ?></tbody>
</table>
