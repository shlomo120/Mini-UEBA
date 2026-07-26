<?php
/** @var array $connectors @var ?string $error */
?>
<div class="filterbar">
  <div class="muted small">Onboard and manage data sources. Health tells you at a glance whether a source is healthy, noisy, or broken.</div>
  <span class="spacer"></span>
  <a class="btn" href="/connectors/new">+ New connector</a>
</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<?php if (!$connectors): ?>
  <div class="empty big">No connectors yet. <a href="/connectors/new">Add your first source</a> — webhook, syslog, Windows, SNMP, or file import.</div>
<?php else: ?>
<table class="tbl">
  <thead><tr><th>Source</th><th>Type</th><th>Parser</th><th>Health</th><th>Last event</th><th>Events/h</th><th>Enabled</th><th></th></tr></thead>
  <tbody>
  <?php foreach ($connectors as $c): $id = $c['id'] ?? ''; $h = $c['health'] ?? []; ?>
    <tr>
      <td><b><?= e($c['label'] ?? $c['name'] ?? '') ?></b><div class="muted small"><?= e($c['name'] ?? '') ?></div></td>
      <td><span class="chip"><?= e(source_label($c['source_type'] ?? '')) ?></span></td>
      <td class="mono small"><?= e($c['parser_name'] ?? '—') ?></td>
      <td><?= health_badge($h['status'] ?? 'unknown') ?><div class="muted small"><?= e($h['reason'] ?? '') ?></div></td>
      <td class="mono small"><?= fmt_time($h['last_event_at'] ?? null) ?></td>
      <td class="mono"><?= e((string) ($h['events_last_hour'] ?? 0)) ?></td>
      <td>
        <form method="post" action="/connectors/<?= e(rawurlencode($id)) ?>/toggle" class="inline">
          <input type="hidden" name="enabled" value="<?= !empty($c['enabled']) ? '0' : '1' ?>">
          <button class="btn xs <?= !empty($c['enabled']) ? 'on' : 'ghost' ?>" type="submit"><?= !empty($c['enabled']) ? 'Enabled' : 'Disabled' ?></button>
        </form>
      </td>
      <td><a class="btn xs" href="/connectors/<?= e(rawurlencode($id)) ?>/edit">Edit</a></td>
    </tr>
  <?php endforeach; ?>
  </tbody>
</table>
<?php endif; ?>
