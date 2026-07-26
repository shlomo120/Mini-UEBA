<?php /** @var array $rows @var string $type */ ?>
<?php if (!$rows): ?><div class="empty">No entity activity yet.</div><?php else: ?>
<table class="tbl">
  <thead><tr><th><?= e(ucfirst($type)) ?></th><th>Events</th><th>Alerts</th><th>Max sev</th></tr></thead>
  <tbody>
  <?php foreach ($rows as $row): ?>
    <tr>
      <td><a href="<?= url('/entities/' . rawurlencode($type) . '/' . rawurlencode($row['entity_value'] ?? '')) ?>"><?= e($row['entity_value'] ?? '') ?></a></td>
      <td class="mono"><?= e((string) ($row['events'] ?? 0)) ?></td>
      <td class="mono"><?= e((string) ($row['alerts'] ?? 0)) ?></td>
      <td><?= severity_pill($row['max_severity'] ?? 'info') ?></td>
    </tr>
  <?php endforeach; ?>
  </tbody>
</table>
<?php endif; ?>
