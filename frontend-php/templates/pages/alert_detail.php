<?php
/** @var array $detail @var ?string $error   (rendered as a fragment inside the expand row) */
if ($error) { echo '<div class="alert-err">' . e($error) . '</div>'; return; }
$alert = $detail['alert'] ?? [];
$evidence = $detail['evidence'] ?? [];
?>
<div class="alert-detail">
  <div class="ad-head">
    <div>
      <div class="ad-action"><b>Recommended action:</b> <?= e($alert['recommended_action'] ?? '—') ?></div>
      <div class="muted small"><?= e($alert['summary'] ?? '') ?> · confidence <?= e(number_format((float) ($alert['confidence'] ?? 0), 2)) ?> · <?= e((string) ($alert['evidence_count'] ?? 0)) ?> events</div>
    </div>
    <form class="ad-disp" onsubmit="return UEBA.setDisposition(event,'<?= e($alert['alert_id'] ?? '') ?>')">
      <select name="disposition">
        <?php foreach (['open', 'acknowledged', 'investigating', 'true_positive', 'false_positive', 'closed'] as $o): ?>
          <option value="<?= $o ?>" <?= ($alert['disposition'] ?? 'open') === $o ? 'selected' : '' ?>><?= str_replace('_', ' ', $o) ?></option>
        <?php endforeach; ?>
      </select>
      <button class="btn xs" type="submit">Save</button>
    </form>
  </div>
  <table class="tbl compact">
    <thead><tr><th>Δt</th><th>Time</th><th>Event</th><th>Host</th><th>User</th><th>Source</th><th></th></tr></thead>
    <tbody>
    <?php foreach ($evidence as $ev): $off = (int) ($ev['time_offset_seconds'] ?? 0); ?>
      <tr class="<?= ($ev['role'] ?? '') === 'anchor' ? 'anchor' : '' ?>">
        <td class="mono small"><?= $off === 0 ? '★' : ($off > 0 ? '+' : '') . $off . 's' ?></td>
        <td class="mono small"><?= fmt_time($ev['event_time'] ?? null) ?></td>
        <td><?= e($ev['title'] ?? $ev['event_id'] ?? '') ?> <span class="muted small"><?= e((string) ($ev['windows_event_id'] ?? $ev['event_id'] ?? '')) ?></span></td>
        <td class="mono small"><?= e($ev['host'] ?? '') ?></td>
        <td class="mono small"><?= e($ev['user'] ?? '') ?></td>
        <td><span class="chip"><?= e(source_label($ev['source_type'] ?? '')) ?></span></td>
        <td><button class="btn xs ghost" type="button"
            onclick="UEBA.correlate('<?= e($ev['event_uid'] ?? '') ?>','user,ip',5)">Correlate</button></td>
      </tr>
    <?php endforeach; ?>
    </tbody>
  </table>
</div>
