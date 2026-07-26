<?php
/** @var array $u @var ?string $error */
$timeline = $u['timeline'] ?? [];
$alerts = $u['related_alerts'] ?? [];
$name = $u['user'] ?? '';
?>
<a href="/users" class="muted small">← All entities</a>
<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<div class="grid-2">
  <section class="card">
    <h3>Related alerts (behavioral anomalies)</h3>
    <?php if (!$alerts): ?><div class="empty">No alerts for <?= e($name) ?>.</div><?php else: ?>
    <table class="tbl"><thead><tr><th>Sev</th><th>Rule</th><th>When</th></tr></thead><tbody>
      <?php foreach ($alerts as $a): ?>
        <tr><td><?= severity_pill($a['severity'] ?? '') ?></td><td><?= e($a['rule_name'] ?? '') ?></td><td class="mono small"><?= fmt_time($a['last_seen'] ?? null) ?></td></tr>
      <?php endforeach; ?>
    </tbody></table>
    <?php endif; ?>
  </section>

  <section class="card">
    <h3>Activity timeline</h3>
    <?php if (!$timeline): ?><div class="empty">No recent events.</div><?php else: ?>
    <table class="tbl expandable compact" id="user-tl">
      <thead><tr><th>Time</th><th>Sev</th><th>Event</th><th>Src IP</th><th></th></tr></thead>
      <tbody>
      <?php foreach ($timeline as $ev): $uid = $ev['event_uid'] ?? ''; ?>
        <tr class="row" data-detail="/events/<?= e(rawurlencode($uid)) ?>/detail" data-rowid="ut-<?= e($uid) ?>">
          <td class="mono small"><?= fmt_time($ev['event_time'] ?? null) ?></td>
          <td><?= severity_pill($ev['severity'] ?? 'info') ?></td>
          <td><?= e($ev['title'] ?? '') ?></td>
          <td class="mono small"><?= e($ev['src_ip'] ?? '') ?></td>
          <td><button class="btn xs" type="button" onclick="event.stopPropagation();UEBA.correlate('<?= e($uid) ?>','user,ip',5)">Correlate</button></td>
        </tr>
        <tr class="detail-row" id="ut-<?= e($uid) ?>"><td colspan="5"><div class="detail-slot muted">Loading…</div></td></tr>
      <?php endforeach; ?>
      </tbody>
    </table>
    <?php endif; ?>
  </section>
</div>
