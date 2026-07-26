<?php
/** @var array $sources @var ?string $error */
$buckets = ['down' => [], 'degraded' => [], 'noisy' => [], 'healthy' => [], 'unknown' => []];
foreach ($sources as $s) { $buckets[$s['status'] ?? 'unknown'][] = $s; }
?>
<div class="muted small" style="margin-bottom:12px">Operational view — is each source healthy, noisy, or broken? Separate from the analyst investigation flow.</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<div class="stat-row">
  <div class="stat crit"><div class="stat-n"><?= count($buckets['down']) ?></div><div class="stat-l">Down</div></div>
  <div class="stat high"><div class="stat-n"><?= count($buckets['degraded']) + count($buckets['noisy']) ?></div><div class="stat-l">Degraded / noisy</div></div>
  <div class="stat"><div class="stat-n"><?= count($buckets['healthy']) ?></div><div class="stat-l">Healthy</div></div>
  <div class="stat"><div class="stat-n"><?= count($buckets['unknown']) ?></div><div class="stat-l">No data yet</div></div>
</div>

<?php if (!$sources): ?>
  <div class="empty big">No sources configured. <a href="/connectors">Add a connector</a>.</div>
<?php else: ?>
<table class="tbl">
  <thead><tr><th>Source</th><th>Type</th><th>Status</th><th>Last event</th><th>Events/h</th><th>Events/24h</th><th>Errors/h</th><th>Last error</th></tr></thead>
  <tbody>
  <?php foreach (['down', 'degraded', 'noisy', 'healthy', 'unknown'] as $st): foreach ($buckets[$st] as $s): ?>
    <tr>
      <td><b><?= e($s['label'] ?? $s['name'] ?? '') ?></b></td>
      <td><span class="chip"><?= e(source_label($s['source_type'] ?? '')) ?></span></td>
      <td><?= health_badge($s['status'] ?? 'unknown') ?></td>
      <td class="mono small"><?= fmt_time($s['last_event_at'] ?? null) ?></td>
      <td class="mono"><?= e((string) ($s['events_last_hour'] ?? 0)) ?></td>
      <td class="mono"><?= e((string) ($s['events_last_24h'] ?? 0)) ?></td>
      <td class="mono"><?= e((string) ($s['error_count_last_hour'] ?? 0)) ?></td>
      <td class="muted small"><?= e($s['last_error'] ?? '') ?></td>
    </tr>
  <?php endforeach; endforeach; ?>
  </tbody>
</table>
<?php endif; ?>
