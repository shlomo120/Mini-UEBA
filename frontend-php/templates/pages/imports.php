<?php
/** @var array $jobs @var string $csrf @var ?string $error */
?>
<section class="card">
  <h3>Upload logs <span class="muted small">— the day-one workflow: drop a file and start investigating</span></h3>
  <form method="post" action="/imports/upload" enctype="multipart/form-data" class="upload-form">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <input type="file" name="file" accept=".xml,.evtx,.clixml,.json,.jsonl,.csv,.log" required>
    <button class="btn" type="submit">Upload &amp; parse</button>
    <span class="muted small">EVTX XML · CLIXML · JSON/JSONL · CSV · syslog</span>
  </form>
</section>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<section class="card">
  <h3>Import history</h3>
  <?php if (!$jobs): ?><div class="empty">No imports yet.</div><?php else: ?>
  <table class="tbl">
    <thead><tr><th>File</th><th>Status</th><th>Events</th><th>OK</th><th>Failed</th><th>Deduped</th><th>Parser</th><th>Finished</th><th>Error</th></tr></thead>
    <tbody>
    <?php foreach ($jobs as $j):
      $st = $j['status'] ?? '';
      $cls = ['completed' => 'ok', 'partial' => 'warn', 'failed' => 'bad', 'processing' => 'warn', 'pending' => 'warn'][$st] ?? '';
    ?>
      <tr>
        <td><b><?= e($j['filename'] ?? '') ?></b></td>
        <td><span class="pill status-<?= e($cls) ?>"><?= e($st) ?></span></td>
        <td class="mono"><?= e((string) ($j['event_count'] ?? 0)) ?></td>
        <td class="mono"><?= e((string) ($j['events_ok'] ?? 0)) ?></td>
        <td class="mono"><?= e((string) ($j['events_failed'] ?? 0)) ?></td>
        <td class="mono"><?= e((string) ($j['events_deduped'] ?? 0)) ?></td>
        <td class="mono small"><?= e($j['parser_name'] ?? '') ?></td>
        <td class="mono small"><?= fmt_time($j['finished_at'] ?? null) ?></td>
        <td class="muted small"><?= e($j['error_message'] ?? '') ?></td>
      </tr>
    <?php endforeach; ?>
    </tbody>
  </table>
  <?php endif; ?>
</section>
