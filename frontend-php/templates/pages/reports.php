<?php /** Reports & exports (Phase 9) — server-side CSV, simple and product-aligned. */ ?>
<div class="muted small" style="margin-bottom:12px">Server-generated exports (scope-applied to your visibility). Inline CSV export is also on the Alerts and Events pages.</div>

<div class="grid-2">
  <section class="card">
    <h3>Alert export</h3>
    <p class="muted small">All alerts you can see, as CSV (rule, severity, confidence, entity, evidence, disposition).</p>
    <a class="btn" href="/reports/alerts/download">Download alerts.csv</a>
  </section>
  <section class="card">
    <h3>Event export</h3>
    <p class="muted small">Recent normalized events you can see, as CSV (time, severity, category, host, user, IPs, source).</p>
    <a class="btn" href="/reports/events/download">Download events.csv</a>
  </section>
  <section class="card">
    <h3>Object-storage delivery</h3>
    <p class="muted small">Backend: <span class="chip"><?= e($archive_backend ?? 'unknown') ?></span>
      <?= ($archive_enabled ?? false) ? '' : '<span class="mute-tag">disabled</span>' ?></p>
    <?php if ($isAdmin ?? false): ?>
      <?php if ($archive_enabled ?? false): ?>
        <form method="post" action="/reports/deliver" class="inline">
          <input type="hidden" name="kind" value="alerts"><button class="btn" type="submit">Deliver alerts.csv →</button>
        </form>
        <form method="post" action="/reports/deliver" class="inline">
          <input type="hidden" name="kind" value="events"><button class="btn" type="submit">Deliver events.csv →</button>
        </form>
      <?php else: ?>
        <p class="muted small">Set <code>ARCHIVE_BACKEND=local|s3</code> to enable delivery. Scheduled delivery: <code>REPORT_DELIVERY_ENABLED=1</code>.</p>
      <?php endif; ?>
    <?php endif; ?>
  </section>
</div>

<?php if ($isAdmin ?? false): ?>
<section class="card" style="margin-top:16px">
  <h3>Recent deliveries</h3>
  <?php if (empty($deliveries)): ?>
    <div class="empty">No deliveries yet.</div>
  <?php else: ?>
    <table class="tbl compact">
      <thead><tr><th>When</th><th>Kind</th><th>Trigger</th><th>Status</th><th>Rows</th><th>Object / error</th></tr></thead>
      <tbody>
      <?php foreach ($deliveries as $d): ?>
        <tr>
          <td class="mono small"><?= fmt_time($d['created_at'] ?? null) ?></td>
          <td><?= e($d['kind'] ?? '') ?></td>
          <td class="muted small"><?= e($d['trigger'] ?? '') ?></td>
          <td><?= ($d['status'] ?? '') === 'ok' ? health_badge('healthy') : health_badge('down') ?></td>
          <td class="mono"><?= e((string) ($d['row_count'] ?? '')) ?></td>
          <td class="mono small"><?= e($d['object_uri'] ?? $d['error'] ?? '') ?></td>
        </tr>
      <?php endforeach; ?>
      </tbody>
    </table>
  <?php endif; ?>
</section>
<?php endif; ?>
