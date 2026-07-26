<?php
/** @var array $r @var ?string $error   (fragment injected into #test-result) */
if ($error) { echo '<div class="alert-err">' . e($error) . '</div>'; return; }
$norm = $r['normalized'] ?? [];
$errs = $r['errors'] ?? [];
?>
<div class="test-summary <?= !empty($r['ok']) ? 'ok' : 'bad' ?>">
  Parser: <b><?= e($r['parser'] ?? '—') ?></b> ·
  <?= e((string) ($r['event_count'] ?? 0)) ?> normalized · <?= e((string) ($r['error_count'] ?? 0)) ?> errors
</div>
<?php foreach ($norm as $ev): ?>
  <div class="norm-preview">
    <div class="np-line"><?= severity_pill($ev['severity'] ?? 'info') ?> <b><?= e($ev['title'] ?? '') ?></b>
      <span class="muted small"><?= e($ev['source_subtype'] ?? '') ?></span></div>
    <div class="np-fields mono small">
      <?php foreach (['host', 'user', 'src_ip', 'dst_ip', 'event_id', 'windows_event_id'] as $k): if (!empty($ev[$k])): ?>
        <span><?= e($k) ?>=<?= e((string) $ev[$k]) ?></span>
      <?php endif; endforeach; ?>
    </div>
    <div class="muted small">keys: <?= e(implode(' ', $ev['correlation_keys'] ?? [])) ?></div>
  </div>
<?php endforeach; ?>
<?php foreach ($errs as $er): ?>
  <div class="alert-err small"><?= e($er['reason'] ?? '') ?>: <?= e($er['fragment'] ?? '') ?></div>
<?php endforeach; ?>
