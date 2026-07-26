<?php
/** Event table rows — shared by the full page and the live in-place refresh fragment.
 * @var array $events @var bool $isAdmin */
if (!$events): ?>
  <tr class="empty-row"><td colspan="10"><div class="empty"><span class="empty-title">No events match</span>Try widening the time range or clearing a filter. New events appear here automatically.</div></td></tr>
<?php else: foreach ($events as $ev): $uid = $ev['event_uid'] ?? ''; $muted = (($ev['suppressed'] ?? '') === 'muted'); $incident = !empty($ev['incident']); ?>
    <tr class="row<?= $muted ? ' muted-row' : '' ?><?= $incident ? ' incident-row' : '' ?>" data-detail="/events/<?= e(rawurlencode($uid)) ?>/detail" data-rowid="e-<?= e($uid) ?>" data-id="<?= e($uid) ?>">
      <td class="selcell"><input type="checkbox" class="row-check" aria-label="select row" onclick="event.stopPropagation();UEBA.toggleSelect(this)"></td>
      <td class="mono small"><?= fmt_time($ev['event_time'] ?? null) ?></td>
      <td><?= severity_pill($ev['severity'] ?? 'info') ?></td>
      <td><?= e($ev['title'] ?? '') ?> <span class="muted small"><?= e((string) ($ev['windows_event_id'] ?? $ev['event_id'] ?? '')) ?></span><?= $incident ? '<span class="incident-tag">incident</span>' : '' ?><?= $muted ? '<span class="mute-tag">muted</span>' : '' ?></td>
      <td class="small"><?= category_pill($ev['category'] ?? '') ?></td>
      <td class="mono small"><?= e($ev['host'] ?? '') ?></td>
      <td class="mono small"><?= e($ev['user'] ?? '') ?></td>
      <td class="mono small"><?= e($ev['src_ip'] ?? '') ?></td>
      <td><span class="chip"><?= e(source_label($ev['source_type'] ?? '')) ?></span></td>
      <td class="rowactions">
        <button class="btn xs ghost" type="button" onclick="event.stopPropagation();UEBA.toggleDetail(this)">Raw ▾</button>
        <button class="btn xs" type="button" onclick="event.stopPropagation();UEBA.correlate('<?= e($uid) ?>','user,ip',5)">Correlate</button>
        <?php if ($incident): ?>
          <button class="btn xs" type="button" title="Remove incident flag" onclick="event.stopPropagation();UEBA.unflag('<?= e($uid) ?>')">Unflag</button>
        <?php else: ?>
          <button class="btn xs" type="button" title="Flag as incident / event of interest" onclick="event.stopPropagation();UEBA.flag('<?= e($uid) ?>')">Flag</button>
        <?php endif; ?>
        <?php if ($muted): ?>
          <button class="btn xs" type="button" title="Unmute" onclick="event.stopPropagation();UEBA.restore('events','<?= e($uid) ?>')">Unmute</button>
        <?php else: ?>
          <button class="btn xs" type="button" title="Mute this event" onclick="event.stopPropagation();UEBA.mute('events','<?= e($uid) ?>')">Mute</button>
        <?php endif; ?>
        <?php if ($isAdmin): ?>
          <button class="btn xs danger-btn" type="button" title="Delete (hide from all views; evidence preserved)" onclick="event.stopPropagation();UEBA.del('events','<?= e($uid) ?>')">Delete</button>
        <?php endif; ?>
      </td>
    </tr>
    <tr class="detail-row" id="e-<?= e($uid) ?>"><td colspan="10"><div class="detail-slot muted">Loading…</div></td></tr>
<?php endforeach; endif; ?>
