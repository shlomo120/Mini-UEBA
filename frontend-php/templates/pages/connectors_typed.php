<?php
/** Phase 2 — dedicated per-type connector management. Reuses the connectors API,
 *  filtered to one source_type, plus type-specific setup guidance.
 *  @var array $connectors  @var string $type  @var string $label  @var ?string $error */
?>
<div class="filterbar">
  <a href="/integrations" class="muted small">← Integrations</a>
  <span class="spacer"></span>
  <a class="btn" href="<?= e('/connectors/new?type=' . rawurlencode($type)) ?>">+ New <?= e($label) ?> connector</a>
</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<?= \App\Core\View::partial('partials/setup_instructions', ['type' => $type, 'ctx' => []]) ?>

<section class="card">
  <h3><?= e($label) ?> connectors</h3>
  <?php if (!$connectors): ?>
    <div class="empty">No <?= e($label) ?> connectors yet. <a href="<?= e('/connectors/new?type=' . rawurlencode($type)) ?>">Add one</a>.</div>
  <?php else: ?>
  <table class="tbl">
    <thead><tr><th>Source</th><th>Endpoint</th><th>Parser</th><th>Health</th><th>Last event</th><th>Events/h</th><th>Enabled</th><th></th></tr></thead>
    <tbody>
    <?php foreach ($connectors as $c): $id = $c['id'] ?? ''; $h = $c['health'] ?? []; $cfg = $c['config'] ?? []; ?>
      <tr>
        <td><b><?= e($c['label'] ?? $c['name'] ?? '') ?></b><div class="muted small"><?= e($c['name'] ?? '') ?></div></td>
        <td class="mono small">
          <?php
            if ($type === 'syslog') { echo e(($cfg['protocol'] ?? 'udp/tcp') . ' :' . ($cfg['port'] ?? '5514')); }
            elseif ($type === 'snmp') { echo 'udp :' . e($cfg['port'] ?? '1620') . ' · ' . e($cfg['version'] ?? 'v2c/v3'); }
            elseif ($type === 'webhook') { echo e('POST /api/v1/ingest/webhook'); }
            elseif ($type === 'windows_wec') { echo e($cfg['subscription'] ?? 'file-import / WEF'); }
          ?>
        </td>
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
</section>
