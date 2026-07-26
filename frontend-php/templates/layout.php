<?php
/** @var string $content @var string $active @var string $title */
$active = $active ?? '';
$user = \App\Core\Auth::user();
$isAdmin = \App\Core\Auth::isAdmin();
$nav = static fn(string $key, string $href, string $label): string =>
    '<a href="' . e($href) . '" class="nav-item' . ($GLOBALS['__active'] === $key ? ' active' : '') . '">' . e($label) . '</a>';
$GLOBALS['__active'] = $active;
?>
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= e(($title ?? 'Mini UEBA') . ' · ' . config('app_name')) ?></title>
<script>/* apply saved theme before paint (no flash of wrong theme) */
(function(){try{var t=localStorage.getItem('ueba-theme');if(t==='light')document.documentElement.setAttribute('data-theme','light');}catch(e){}})();</script>
<link rel="stylesheet" href="/assets/app.css">
</head>
<body data-page="<?= e($active) ?>">
<div class="app">
  <aside class="sidebar" id="sidebar">
    <div class="brand"><span class="logo">◈</span> <span class="brand-text"><?= e(config('app_name')) ?><span class="brand-sub">Log Anomaly Detector</span></span></div>
    <nav>
      <div class="nav-group">Investigate</div>
      <?= $nav('dashboard', '/', 'Dashboard') ?>
      <?= $nav('alerts', '/alerts', 'Alerts') ?>
      <?= $nav('events', '/events', 'Events') ?>
      <?= $nav('users', '/users', 'Users & Entities') ?>

      <div class="nav-group">Data</div>
      <?= $nav('imports', '/imports', 'File imports') ?>
      <?= $nav('reports', '/reports', 'Reports & exports') ?>

      <?php if ($isAdmin): ?>
        <div class="nav-group">Operate</div>
        <?= $nav('integrations', '/integrations', 'Integrations') ?>
        <?= $nav('connectors', '/connectors', 'Connectors') ?>
        <?= $nav('health', '/health', 'Source health') ?>
        <?= $nav('platform', '/platform-health', 'Platform health') ?>
        <?= $nav('accounts', '/accounts', 'User management') ?>
        <?= $nav('settings', '/settings', 'Detection settings') ?>
      <?php endif; ?>
    </nav>
    <div class="sidebar-foot">
      <div class="who"><?= e($user['name'] ?? 'User') ?><span class="role"><?= e($user['role'] ?? '') ?></span></div>
      <a href="/logout" class="logout">Sign out</a>
    </div>
  </aside>

  <main class="main">
    <header class="topbar">
      <button class="hamburger" onclick="document.getElementById('sidebar').classList.toggle('open')">☰</button>
      <h1><?= e($title ?? '') ?></h1>
      <span class="spacer"></span>
      <button type="button" class="theme-toggle" id="theme-toggle" title="Toggle light / dark theme" onclick="UEBA.toggleTheme()">
        <span id="theme-icon">◐</span> <span id="theme-label">Theme</span>
      </button>
      <span id="live-indicator" class="live-indicator" title="Live updates">
        <span class="live-dot"></span><span id="live-text">live</span>
      </span>
    </header>
    <div id="live-pill" class="live-pill" hidden></div>
    <div class="content"><?= $content ?></div>
  </main>
</div>

<!-- Correlation drawer: the star feature, one click from any event. -->
<div id="corr-backdrop" class="drawer-backdrop" onclick="UEBA.closeCorrelation()"></div>
<aside id="corr-drawer" class="drawer"><div id="corr-body"></div></aside>

<script src="/assets/app.js"></script>
</body>
</html>
