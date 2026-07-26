<?php /** Bulk action bar — appears when one or more rows are selected. @var bool $isAdmin */ ?>
<div id="bulk-bar" class="bulk-bar" hidden>
  <span class="bulk-count"><b id="bulk-n">0</b> selected</span>
  <div class="bulk-actions">
    <button class="btn xs" type="button" onclick="UEBA.bulkCorrelate()" title="Correlate the selected events">Correlate</button>
    <button class="btn xs" type="button" onclick="UEBA.bulkFlag()" title="Flag selected events as incidents">Flag incident</button>
    <button class="btn xs" type="button" onclick="UEBA.bulkDraft()" title="Draft a message for the selected items">Draft message</button>
    <button class="btn xs" type="button" onclick="UEBA.bulkMute()" title="Mute the selected items">Mute</button>
    <?php if ($isAdmin ?? false): ?>
      <button class="btn xs danger-btn" type="button" onclick="UEBA.bulkDelete()" title="Delete the selected items">Delete</button>
    <?php endif; ?>
    <button class="btn xs ghost" type="button" onclick="UEBA.clearSelection()">Clear</button>
  </div>
</div>
