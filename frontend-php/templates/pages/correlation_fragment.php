<?php
/** @var array $c @var array $req @var ?string $error   (drawer body fragment) */
if ($error) { echo '<div class="drawer-head"><b>Correlation</b><button class="x" onclick="UEBA.closeCorrelation()">✕</button></div><div class="alert-err">' . e($error) . '</div>'; return; }
$anchor = $c['anchor_event'] ?? [];
$matched = $c['matched_events'] ?? [];
$stats = $c['grouped_stats'] ?? [];
$pivots = $c['requested_pivots'] ?? [];
$eventId = $anchor['event_uid'] ?? ($req['event_id'] ?? '');
$win = $req['window_minutes'] ?? 5;
$allPivots = ['user', 'ip', 'host', 'eventid', 'dst_ip', 'source'];
?>
<div class="drawer-head">
  <div><b>Correlation</b><div class="muted small"><?= e($anchor['title'] ?? '') ?> · <?= e(fmt_time($anchor['event_time'] ?? null)) ?></div></div>
  <button class="x" onclick="UEBA.closeCorrelation()">✕</button>
</div>

<div class="corr-controls">
  <span class="muted small">Pivot:</span>
  <?php foreach ($allPivots as $p): $on = in_array($p, $pivots, true); ?>
    <button class="chip <?= $on ? 'on' : '' ?>" onclick="UEBA.togglePivot('<?= e($p) ?>')"><?= e($p) ?></button>
  <?php endforeach; ?>
  <span class="spacer"></span>
  <label class="muted small">Window
    <select onchange="UEBA.reCorrelate(this.value)">
      <?php foreach ([1, 5, 15, 60, 240] as $m): ?><option value="<?= $m ?>" <?= $win == $m ? 'selected' : '' ?>><?= $m ?>m</option><?php endforeach; ?>
    </select>
  </label>
</div>

<div class="corr-stats">
  <span><b><?= e((string) ($c['matched_count'] ?? 0)) ?></b> related</span>
  <span><b><?= e((string) ($stats['event_types'] ?? 0)) ?></b> types</span>
  <span><b><?= e((string) ($stats['hosts'] ?? 0)) ?></b> hosts</span>
  <span><b><?= e((string) ($stats['ips'] ?? 0)) ?></b> IPs</span>
  <span><b><?= e((string) ($stats['source_types'] ?? 0)) ?></b> sources</span>
  <?php if (($stats['alerted_count'] ?? 0) > 0): ?><span class="danger"><b><?= e((string) $stats['alerted_count']) ?></b> ⚠ alerted</span><?php endif; ?>
</div>

<?php if (!empty($c['linked_alerts'])): ?>
<div class="linked">
  <div class="muted small">Linked detections</div>
  <?php foreach ($c['linked_alerts'] as $la): ?>
    <a class="linked-alert" href="<?= url('/alerts', ['rule' => $la['rule_code'] ?? '']) ?>"><?= severity_pill($la['severity'] ?? '') ?> <?= e($la['rule_name'] ?? '') ?></a>
  <?php endforeach; ?>
</div>
<?php endif; ?>

<div class="corr-list">
  <?php foreach ($matched as $m): $off = (int) ($m['time_offset_seconds'] ?? 0); $anchorRow = !empty($m['is_anchor']); ?>
    <div class="corr-item <?= $anchorRow ? 'anchor' : '' ?> <?= !empty($m['has_alert']) ? 'alerted' : '' ?>">
      <span class="dt mono"><?= $anchorRow ? '★ anchor' : (($off > 0 ? '+' : '') . $off . 's') ?></span>
      <span class="ev"><?= e($m['title'] ?? $m['event_id'] ?? '') ?>
        <span class="muted small"><?= e((string) ($m['windows_event_id'] ?? $m['event_id'] ?? '')) ?></span></span>
      <span class="why muted small"><?= e($m['relationship_reason'] ?? '') ?></span>
      <span class="meta muted small"><?= e($m['host'] ?? '') ?> <?= e($m['user'] ?? '') ?> <?= e($m['src_ip'] ?? '') ?></span>
    </div>
  <?php endforeach; ?>
</div>
<script>window.UEBA && UEBA.setCorrelationContext(<?= json_encode($eventId) ?>, <?= json_encode($pivots) ?>, <?= (int) $win ?>);</script>
