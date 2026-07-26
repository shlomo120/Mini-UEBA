<?php
/** @var array $ev @var ?string $error  (fragment) */
if ($error) { echo '<div class="alert-err">' . e($error) . '</div>'; return; }
$fields = [
    'Event time' => $ev['event_time'] ?? '', 'Source' => source_label($ev['source_type'] ?? ''),
    'Subtype' => $ev['source_subtype'] ?? '', 'Severity' => $ev['severity'] ?? '',
    'Category' => $ev['category'] ?? '', 'Channel' => $ev['channel'] ?? '',
    'Provider' => $ev['provider'] ?? '', 'Host' => $ev['host'] ?? '',
    'User' => $ev['user'] ?? '', 'Src IP' => $ev['src_ip'] ?? '', 'Dst IP' => $ev['dst_ip'] ?? '',
    'Event ID' => $ev['windows_event_id'] ?? $ev['event_id'] ?? '',
];
?>
<?php $uid = $ev['event_uid'] ?? ''; $incident = !empty($ev['incident']); ?>
<div class="event-detail">
  <div class="ad-head">
    <div><?php if ($incident): ?><span class="incident-tag">incident</span> <span class="muted small">flagged as an event of interest</span><?php endif; ?></div>
    <div class="ad-disp">
      <button class="btn xs" type="button" title="Draft an email / WhatsApp message for this event" onclick="UEBA.draftMessage('events',['<?= e($uid) ?>'])">Draft message</button>
      <?php if ($incident): ?>
        <button class="btn xs" type="button" onclick="UEBA.unflag('<?= e($uid) ?>')">Remove incident flag</button>
      <?php else: ?>
        <button class="btn xs" type="button" title="Flag as incident / event of interest" onclick="UEBA.flag('<?= e($uid) ?>')">Flag as incident</button>
      <?php endif; ?>
    </div>
  </div>
  <div class="fields">
    <?php foreach ($fields as $k => $v): if ($v === '' || $v === null) continue; ?>
      <div class="field"><span class="fk"><?= e($k) ?></span><span class="fv mono"><?= e((string) $v) ?></span></div>
    <?php endforeach; ?>
  </div>
  <?php if (!empty($ev['correlation_keys'])): ?>
    <div class="pivot-row">
      <span class="muted small">Correlate by:</span>
      <button class="chip btn" onclick="UEBA.correlate('<?= e($ev['event_uid'] ?? '') ?>','user',5)">user</button>
      <button class="chip btn" onclick="UEBA.correlate('<?= e($ev['event_uid'] ?? '') ?>','ip',5)">ip</button>
      <button class="chip btn" onclick="UEBA.correlate('<?= e($ev['event_uid'] ?? '') ?>','host',5)">host</button>
      <button class="chip btn" onclick="UEBA.correlate('<?= e($ev['event_uid'] ?? '') ?>','eventid',5)">eventid</button>
    </div>
  <?php endif; ?>
  <details><summary class="muted small">Raw event</summary>
    <pre class="raw"><?= e($ev['raw_event'] ?? $ev['message'] ?? '') ?></pre>
  </details>
</div>
