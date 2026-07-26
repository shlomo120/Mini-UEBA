<?php
/** User management. @var array $users @var string $csrf @var ?string $error */
$total = count($users);
$admins = 0; $disabled = 0;
foreach ($users as $u) { if (($u['role'] ?? '') === 'admin') { $admins++; } if (($u['status'] ?? '') !== 'active') { $disabled++; } }
?>
<div class="muted small" style="margin-bottom:14px">
  Manage sign-in users, roles, and visibility scopes. Managed users sign in with their email + password.
  <b>Admins</b> see everything; <b>analysts/viewers</b> are limited to their scopes (an allow-list). No scopes = unrestricted.
</div>

<?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>

<div class="stat-row">
  <div class="stat"><div class="stat-n"><?= (int) $total ?></div><div class="stat-l">Users</div></div>
  <div class="stat"><div class="stat-n"><?= (int) $admins ?></div><div class="stat-l">Admins</div></div>
  <div class="stat"><div class="stat-n"><?= (int) $disabled ?></div><div class="stat-l">Disabled</div></div>
</div>

<section class="card">
  <h3>Add user</h3>
  <form method="post" action="/accounts/new" class="form grid-form">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <label>Email<input name="email" type="email" placeholder="user@org" required autocomplete="off"></label>
    <label>Display name<input name="display_name" placeholder="Jane Analyst"></label>
    <label>Role
      <select name="role">
        <?php foreach (['analyst', 'viewer', 'admin'] as $role): ?><option value="<?= $role ?>"><?= $role ?></option><?php endforeach; ?>
      </select></label>
    <label>Initial password<input name="password" type="password" placeholder="Set a password" required autocomplete="new-password"></label>
    <div class="form-actions grid-actions"><button class="btn primary" type="submit">Create user</button></div>
  </form>
</section>

<section class="card">
  <h3>Users <span class="muted small">(<?= (int) $total ?>)</span></h3>
  <?php if (!$users): ?>
    <div class="empty"><span class="empty-title">No users yet</span>Add your first user above. Give day-to-day analysts a scoped role and keep admins few.</div>
  <?php else: ?>
  <table class="tbl">
    <thead><tr><th>Email</th><th>Name</th><th>Role</th><th>Status</th><th>Visibility</th><th class="rowactions">Actions</th></tr></thead>
    <tbody>
    <?php foreach ($users as $u): $id = $u['id'] ?? ''; $sc = (int) ($u['scope_count'] ?? 0); $isAdminU = ($u['role'] ?? '') === 'admin'; ?>
      <tr>
        <td><b><?= e($u['email'] ?? '') ?></b></td>
        <td class="muted small"><?= e($u['display_name'] ?? '—') ?></td>
        <td><?= role_badge($u['role'] ?? '') ?></td>
        <td><?= ($u['status'] ?? '') === 'active' ? '<span class="pill status-ok">active</span>' : '<span class="pill status-bad">' . e($u['status'] ?? 'disabled') . '</span>' ?></td>
        <td class="small">
          <?php if ($isAdminU): ?><span class="muted">all data (admin)</span>
          <?php elseif ($sc === 0): ?><span class="muted">unrestricted</span>
          <?php else: ?><span class="chip"><?= $sc ?> scope<?= $sc > 1 ? 's' : '' ?></span><?php endif; ?>
        </td>
        <td class="rowactions">
          <a class="btn xs" href="/accounts/<?= e(rawurlencode($id)) ?>/edit">Edit</a>
        </td>
      </tr>
    <?php endforeach; ?>
    </tbody>
  </table>
  <?php endif; ?>
</section>
