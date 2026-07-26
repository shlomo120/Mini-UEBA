<?php
/** Edit user + scopes. @var array $user @var string $id @var string $csrf @var ?string $error */
$u = $user ?? [];
$scopeLines = '';
foreach (($u['scopes'] ?? []) as $s) { $scopeLines .= ($s['scope_type'] ?? '') . '=' . ($s['scope_value'] ?? '') . "\n"; }
$status = $u['status'] ?? 'active';
?>
<a href="/accounts" class="muted small">← Back to users</a>
<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<div class="acct-head">
  <h2><?= e($u['display_name'] ?: ($u['email'] ?? 'User')) ?></h2>
  <div class="acct-meta">
    <?= role_badge($u['role'] ?? '') ?>
    <?= $status === 'active' ? '<span class="pill status-ok">active</span>' : '<span class="pill status-bad">' . e($status) . '</span>' ?>
    <span class="muted small mono"><?= e($u['email'] ?? '') ?></span>
  </div>
</div>

<form class="card form" method="post" action="/accounts/<?= e(rawurlencode($id)) ?>/save"
      onsubmit="return (this.status.value!=='disabled') || confirm('Disable this user? They will be unable to sign in until re-enabled.');">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">

  <h3>Identity</h3>
  <div class="grid-form">
    <label>Email<input name="email" value="<?= e($u['email'] ?? '') ?>"></label>
    <label>Display name<input name="display_name" value="<?= e($u['display_name'] ?? '') ?>"></label>
  </div>

  <h3 style="margin-top:16px">Access</h3>
  <div class="grid-form">
    <label>Role
      <select name="role">
        <?php foreach (['analyst', 'viewer', 'admin'] as $role): ?>
          <option value="<?= $role ?>" <?= ($u['role'] ?? '') === $role ? 'selected' : '' ?>><?= $role ?></option>
        <?php endforeach; ?>
      </select></label>
    <label>Status
      <select name="status">
        <?php foreach (['active', 'disabled'] as $st): ?>
          <option value="<?= $st ?>" <?= $status === $st ? 'selected' : '' ?>><?= $st ?></option>
        <?php endforeach; ?>
      </select></label>
  </div>
  <p class="hint">Disabling a user blocks sign-in immediately (reversible). Admins bypass all scopes.</p>

  <h3 style="margin-top:16px">Password</h3>
  <label>Reset password <span class="muted small">(leave blank to keep current)</span>
    <input name="password" type="password" placeholder="New password" autocomplete="new-password"></label>

  <h3 style="margin-top:16px">Visibility scopes</h3>
  <label>One per line, as <code>type=value</code>
    <textarea name="scopes" rows="5" class="mono" placeholder="source_type=syslog&#10;cidr=10.0.0.0/8&#10;host=WIN10-FIN-042"><?= e(trim($scopeLines)) ?></textarea>
  </label>
  <div class="scope-examples">
    <span class="muted small">Insert example:</span>
    <button class="chip btn" type="button" onclick="UEBA.addScope('source_type=syslog')">source_type</button>
    <button class="chip btn" type="button" onclick="UEBA.addScope('host=WIN10-FIN-042')">host</button>
    <button class="chip btn" type="button" onclick="UEBA.addScope('cidr=10.0.0.0/8')">cidr</button>
    <button class="chip btn" type="button" onclick="UEBA.addScope('connector=&lt;uuid&gt;')">connector</button>
  </div>
  <p class="hint">A non-admin with scopes sees only data matching <b>any</b> line. No scopes = unrestricted.</p>

  <div class="form-actions">
    <button class="btn primary" type="submit">Save changes</button>
    <a class="btn ghost" href="/accounts">Cancel</a>
  </div>
</form>

<section class="card">
  <h3>Account security</h3>
  <p class="muted small">If this user is locked out after repeated failed sign-ins, clear the lockout here.</p>
  <form method="post" action="/accounts/<?= e(rawurlencode($id)) ?>/unlock" class="inline">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <button class="btn" type="submit">Unlock sign-in</button>
  </form>
</section>
