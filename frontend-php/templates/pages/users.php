<?php
/** @var array $entities @var string $entity_type @var ?string $error */
?>
<?php $labels = ['user' => 'Users', 'host' => 'Hosts', 'ip' => 'IPs']; ?>
<div class="toolbar">
  <nav class="tabnav" role="tablist" aria-label="Entity type">
    <?php foreach ($labels as $k => $label): $on = $entity_type === $k; ?>
      <a class="tab <?= $on ? 'active' : '' ?>" role="tab" aria-selected="<?= $on ? 'true' : 'false' ?>"
         href="<?= url('/users', ['entity_type' => $k]) ?>"><?= e($label) ?></a>
    <?php endforeach; ?>
  </nav>
  <span class="toolbar-right muted small"><b><?= count($entities) ?></b> <?= e(strtolower($labels[$entity_type] ?? 'entities')) ?> shown</span>
</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<?php if (!$entities): ?>
  <div class="empty big"><span class="empty-title">No <?= e(strtolower($labels[$entity_type] ?? 'entity')) ?> activity yet</span>Entities appear here once events reference a <?= e($entity_type) ?>. Upload logs or connect a source to begin.</div>
<?php else: ?>
<table class="tbl">
  <thead><tr><th><?= e(ucfirst($entity_type)) ?></th><th>Events</th><th>Alerts</th><th>Max severity</th><th>Last seen</th><th></th></tr></thead>
  <tbody>
  <?php foreach ($entities as $row): $val = $row['entity_value'] ?? ''; ?>
    <tr>
      <td><a href="<?= url('/entities/' . rawurlencode($entity_type) . '/' . rawurlencode($val)) ?>"><b><?= e($val) ?></b></a></td>
      <td class="mono"><?= e((string) ($row['events'] ?? 0)) ?></td>
      <td class="mono"><?= e((string) ($row['alerts'] ?? 0)) ?></td>
      <td><?= severity_pill($row['max_severity'] ?? 'info') ?></td>
      <td class="mono small"><?= fmt_time($row['last_seen'] ?? null) ?></td>
      <td><a class="btn xs" href="<?= url('/entities/' . rawurlencode($entity_type) . '/' . rawurlencode($val)) ?>">Investigate</a></td>
    </tr>
  <?php endforeach; ?>
  </tbody>
</table>
<?php endif; ?>
