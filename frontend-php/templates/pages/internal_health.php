<?php
/** Phase 4 — internal platform health. @var array $components @var ?string $error */
$order = ['down' => 0, 'degraded' => 1, 'idle' => 2, 'inferred' => 3, 'unknown' => 4, 'up' => 5];
usort($components, static fn($a, $b) => ($order[$a['status']] ?? 9) <=> ($order[$b['status']] ?? 9));
$byStatus = ['down' => 0, 'degraded' => 0, 'idle' => 0, 'inferred' => 0, 'unknown' => 0, 'up' => 0];
foreach ($components as $c) { $byStatus[$c['status']] = ($byStatus[$c['status']] ?? 0) + 1; }
?>
<div class="muted small" style="margin-bottom:12px">Internal component health — databases, services, and collectors. Real probes; components without a health endpoint are inferred from recent activity and labelled as such.</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?> — is python-api reachable?</div><?php endif; ?>

<div class="stat-row">
  <div class="stat"><div class="stat-n"><?= (int) $byStatus['up'] ?></div><div class="stat-l">Up (confirmed)</div></div>
  <div class="stat"><div class="stat-n"><?= (int) $byStatus['idle'] ?></div><div class="stat-l">Idle</div></div>
  <div class="stat"><div class="stat-n"><?= (int) $byStatus['inferred'] ?></div><div class="stat-l">Inferred</div></div>
  <div class="stat high"><div class="stat-n"><?= (int) $byStatus['degraded'] ?></div><div class="stat-l">Degraded</div></div>
  <div class="stat crit"><div class="stat-n"><?= (int) $byStatus['down'] ?></div><div class="stat-l">Down</div></div>
  <div class="stat"><div class="stat-n"><?= (int) $byStatus['unknown'] ?></div><div class="stat-l">Unknown</div></div>
</div>

<table class="tbl">
  <thead><tr><th>Component</th><th>Kind</th><th>Status</th><th>Detail</th><th>Last activity</th><th>Checked</th></tr></thead>
  <tbody>
  <?php foreach ($components as $c): ?>
    <tr>
      <td><b><?= e($c['component'] ?? '') ?></b></td>
      <td><span class="chip"><?= e($c['kind'] ?? '') ?></span></td>
      <?php $st = $c['status'] ?? 'unknown';
        $badge = $st === 'up' ? 'healthy'
               : ($st === 'down' ? 'down'
               : ($st === 'degraded' ? 'degraded'
               : ($st === 'idle' ? 'idle'
               : ($st === 'inferred' ? 'inferred' : 'unknown')))); ?>
      <td><?= health_badge($badge) ?></td>
      <td class="muted small"><?= e($c['detail'] ?? '') ?></td>
      <td class="mono small"><?= fmt_time($c['last_activity'] ?? null) ?></td>
      <td class="mono small"><?= fmt_time($c['checked_at'] ?? null) ?></td>
    </tr>
  <?php endforeach; ?>
  </tbody>
</table>
