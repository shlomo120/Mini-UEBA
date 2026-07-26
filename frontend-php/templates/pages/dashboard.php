<?php
/** @var array $d @var ?string $error */
$sum = $d['summary'] ?? [];
$bySev = $sum['by_severity'] ?? [];
$topUsers = $d['top_users'] ?? [];
$topHosts = $d['top_hosts'] ?? [];
$recent = $d['recent_alerts'] ?? [];
$health = $d['source_health'] ?? [];
$healthRestricted = $d['source_health_restricted'] ?? false;
?>
<?php if ($error): ?><div class="alert-err"><?= e($error) ?> — is python-api reachable?</div><?php endif; ?>

<div class="stat-row">
  <div class="stat"><div class="stat-n"><?= e((string) ($sum['events_24h'] ?? 0)) ?></div><div class="stat-l">Events (24h)</div></div>
  <div class="stat crit"><div class="stat-n"><?= e((string) ($bySev['critical'] ?? 0)) ?></div><div class="stat-l">Critical</div></div>
  <div class="stat high"><div class="stat-n"><?= e((string) ($bySev['high'] ?? 0)) ?></div><div class="stat-l">High</div></div>
  <div class="stat"><div class="stat-n"><?= e((string) count($recent)) ?></div><div class="stat-l">Recent detections</div></div>
</div>

<div class="grid-2">
  <section class="card">
    <h3>Top risks — recent detections</h3>
    <?php if (!$recent): ?><div class="empty">No detections in the last 24h.</div><?php else: ?>
    <table class="tbl">
      <thead><tr><th>Sev</th><th>Rule</th><th>Entity</th><th>When</th><th></th></tr></thead>
      <tbody>
      <?php foreach ($recent as $a): ?>
        <tr>
          <td><?= severity_pill($a['severity'] ?? '') ?></td>
          <td><b><?= e($a['rule_name'] ?? '') ?></b><div class="muted small"><?= e($a['rule_code'] ?? '') ?></div></td>
          <td><?= e(($a['primary_entity_type'] ?? '') . ':' . ($a['primary_entity_value'] ?? '')) ?></td>
          <td class="mono small"><?= fmt_time($a['last_seen'] ?? null) ?></td>
          <td><a class="btn xs" href="<?= url('/alerts', ['rule' => $a['rule_code'] ?? '']) ?>">View</a></td>
        </tr>
      <?php endforeach; ?>
      </tbody>
    </table>
    <?php endif; ?>
  </section>

  <section class="card">
    <h3>Ingestion status</h3>
    <?php $ing = $sum['ingest_by_hour'] ?? []; $max = 1; foreach ($ing as $b) { $max = max($max, (int) ($b['c'] ?? 0)); } ?>
    <?php if (!$ing): ?><div class="empty">No ingestion in the last 24h.</div><?php else: ?>
    <div class="spark">
      <?php foreach ($ing as $b): $h = (int) (($b['c'] ?? 0) / $max * 60); ?>
        <div class="bar" style="height:<?= $h ?>px" title="<?= e((string) ($b['c'] ?? 0)) ?>"></div>
      <?php endforeach; ?>
    </div>
    <div class="muted small">Events per hour (last 24h)</div>
    <?php endif; ?>
    <h3 style="margin-top:18px">Source health</h3>
    <?php if ($healthRestricted): ?>
      <div class="empty">Source health is limited to administrators. Your account has a scoped view of events and alerts.</div>
    <?php elseif (!$health): ?><div class="empty">No sources configured yet. <a href="/connectors">Add a connector</a>.</div><?php else: ?>
    <table class="tbl"><tbody>
      <?php foreach ($health as $s): ?>
        <tr><td><?= e($s['label'] ?? $s['name'] ?? '') ?> <span class="muted small"><?= e(source_label($s['source_type'] ?? '')) ?></span></td>
            <td style="text-align:right"><?= health_badge($s['status'] ?? 'unknown') ?></td></tr>
      <?php endforeach; ?>
    </tbody></table>
    <?php endif; ?>
  </section>

  <section class="card">
    <h3>Top suspicious users</h3>
    <?= \App\Core\View::partial('partials/entity_table', ['rows' => $topUsers, 'type' => 'user']) ?>
  </section>
  <section class="card">
    <h3>Top suspicious hosts</h3>
    <?= \App\Core\View::partial('partials/entity_table', ['rows' => $topHosts, 'type' => 'host']) ?>
  </section>
</div>
