<?php /** @var ?string $error */ ?>
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · <?= e(config('app_name')) ?></title>
<link rel="stylesheet" href="/assets/app.css">
</head><body class="login-body">
<form class="login-card" method="post" action="/login">
  <div class="brand big"><span class="logo">◈</span> <?= e(config('app_name')) ?></div>
  <p class="muted">Log Anomaly Detector</p>
  <?php if ($error): ?><div class="alert-err"><?= e($error) ?></div><?php endif; ?>
  <label>Email<input name="email" type="email" autofocus value="analyst@local"></label>
  <label>Password<input name="password" type="password" value=""></label>
  <button type="submit">Sign in</button>
  <p class="muted small">Dev login: analyst@local / ueba</p>
</form>
</body></html>
