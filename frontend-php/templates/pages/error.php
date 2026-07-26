<?php /** @var int $code @var string $message */ ?>
<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Error <?= e((string) $code) ?></title><link rel="stylesheet" href="/assets/app.css"></head>
<body class="login-body"><div class="login-card">
<div class="brand big">◈</div>
<h2><?= e((string) $code) ?></h2>
<p class="muted"><?= e($message) ?></p>
<a href="/" class="btn">Back to dashboard</a>
</div></body></html>
