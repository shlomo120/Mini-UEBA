<?php
/** Alert table rows — shared by the full page and the live in-place refresh fragment.
 * @var array $alerts @var bool $isAdmin */
if (!$alerts): ?>
  <tr class="empty-row"><td colspan="9"><div class="empty">No alerts match the current filters.</div></td></tr>
<?php else: foreach ($alerts as $a): $id = $a['alert_id'] ?? ''; $muted = (($a['suppressed'] ?? '') === 'muted'); ?>
    <tr class="row<?= $muted ? ' muted-row' : '' ?>" data-detail="/alerts/<?= e(rawurlencode($id)) ?>/detail" data-rowid="a-<?= e($id) ?>" data-id="<?= e($id) ?>">
      <td class="selcell"><input type="checkbox" class="row-check" aria-label="select row" onclick="event.stopPropagation();UEBA.toggleSelect(this)"></td>
      <td><?= severity_pill($a['severity'] ?? '') ?></td>
      <td><b><?= e($a['rule_name'] ?? '') ?></b> <span class="muted small"><?= e($a['rule_code'] ?? '') ?></span><?= $muted ? '<span class="mute-tag">muted</span>' : '' ?></td>
      <td><?= e(($a['primary_entity_type'] ?? '') . ':' . ($a['primary_entity_value'] ?? '')) ?></td>
      <td class="mono num"><?= e(number_format((float) ($a['confidence'] ?? 0), 2)) ?></td>
      <td><?php foreach (($a['source_types'] ?? []) as $s): ?><span class="chip"><?= e(source_label($s)) ?></span><?php endforeach; ?></td>
      <td class="mono small"><?= fmt_time($a['last_seen'] ?? null) ?></td>
      <td class="muted small"><?= e($a['evidence_summary'] ?? '') ?></td>
      <td class="rowactions">
        <button class="btn xs" type="button" onclick="event.stopPropagation();UEBA.toggleDetail(this)">Evidence ▾</button>
        <?php if ($muted): ?>
          <button class="btn xs" type="button" title="Unmute" onclick="event.stopPropagation();UEBA.restore('alerts','<?= e($id) ?>')">Unmute</button>
        <?php else: ?>
          <button class="btn xs" type="button" title="Mute (suppress from active views, keep evidence)" onclick="event.stopPropagation();UEBA.mute('alerts','<?= e($id) ?>')">Mute</button>
        <?php endif; ?>
        <?php if ($isAdmin): ?>
          <button class="btn xs danger-btn" type="button" title="Delete (hide from all views; evidence preserved)" onclick="event.stopPropagation();UEBA.del('alerts','<?= e($id) ?>')">Delete</button>
        <?php endif; ?>
      </td>
    </tr>
    <tr class="detail-row" id="a-<?= e($id) ?>"><td colspan="9"><div class="detail-slot muted">Loading…</div></td></tr>
<?php endforeach; endif; ?>
