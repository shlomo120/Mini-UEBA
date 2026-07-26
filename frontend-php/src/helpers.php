<?php
declare(strict_types=1);

/** Global helpers available in controllers and templates. */

function config(string $key, $default = null)
{
    return $GLOBALS['__config'][$key] ?? $default;
}

/** HTML-escape. Use everywhere untrusted/dynamic text is printed. */
function e($value): string
{
    return htmlspecialchars((string) ($value ?? ''), ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

/** Severity pill matching the current tool's colors (lowercase event / capitalized alert). */
function severity_pill(?string $sev): string
{
    $s = strtolower((string) $sev);
    $map = [
        'critical' => '#f85149', 'high' => '#e3b341', 'medium' => '#58a6ff',
        'low' => '#3fb950', 'info' => '#8b949e',
    ];
    $color = $map[$s] ?? '#8b949e';
    $label = e($sev ?: 'info');
    return "<span class=\"pill\" style=\"background:{$color}1a;border:1px solid {$color}55;color:{$color}\">{$label}</span>";
}

/** Source-health badge (healthy / noisy / degraded / down / unknown). */
function health_badge(?string $status): string
{
    $s = strtolower((string) $status ?: 'unknown');
    $map = [
        'healthy' => ['#3fb950', 'Healthy'], 'noisy' => ['#e3b341', 'Noisy'],
        'degraded' => ['#e3b341', 'Degraded'], 'down' => ['#f85149', 'Down'],
        'unknown' => ['#8b949e', 'Unknown'], 'inferred' => ['#58a6ff', 'Inferred'],
        'idle' => ['#39c5cf', 'Idle'],
    ];
    [$color, $label] = $map[$s] ?? ['#8b949e', ucfirst($s)];
    return "<span class=\"pill\" style=\"background:{$color}1a;border:1px solid {$color}55;color:{$color}\">{$label}</span>";
}

/** Role badge — accent for admin, info for analyst, muted for viewer. */
function role_badge(?string $role): string
{
    $r = strtolower((string) $role);
    $map = ['admin' => '#00b4d8', 'analyst' => '#58a6ff', 'viewer' => '#8b949e'];
    $color = $map[$r] ?? '#8b949e';
    return '<span class="pill" style="background:' . $color . '1a;border:1px solid ' . $color
        . '55;color:' . $color . '">' . e($role ?: '—') . '</span>';
}

/** Category pill with canonical palette color (log-anomaly-detector-palette.html). */
function category_pill(?string $cat): string
{
    $c = (string) $cat;
    if ($c === '') {
        return '';
    }
    // Canonical category -> color from the palette reference.
    $map = [
        'Authentication' => '#58a6ff', 'Account Management' => '#3fb950',
        'Process Execution' => '#ff7b72', 'PowerShell & Scripts' => '#d2a8ff',
        'Software Install' => '#d2a8ff', 'File & Object Access' => '#a5d6ff',
        'RDP & Remote Access' => '#a5d6ff', 'Network Share' => '#79c0ff',
        'Certificate Services' => '#79c0ff', 'Firewall & Network' => '#56d364',
        'System & Startup' => '#8b949e', 'System' => '#8b949e', 'Services' => '#bc8cff',
        'Audit & Policy' => '#e3b341', 'Removable Media' => '#e3b341',
        'Application Errors' => '#ff7b72', 'Windows Update' => '#79c0ff',
        'Sysmon' => '#bc8cff', 'SNMP Trap' => '#56d364', 'Syslog' => '#8b949e',
    ];
    $color = $map[$c] ?? '#8b949e';
    return '<span class="cat-pill" style="border-color:' . $color . '55;color:' . $color
        . ';background:' . $color . '14">' . e($c) . '</span>';
}

function source_label(?string $src): string
{
    $labels = [
        'file_import' => 'File', 'file_upload' => 'File', 'webhook' => 'Webhook',
        'syslog' => 'Syslog', 'snmp' => 'SNMP', 'windows_wec' => 'Windows/WEC', 'sysmon' => 'Sysmon',
    ];
    return $labels[(string) $src] ?? (string) $src;
}

/** Relative-ish time formatting for scan-friendly tables. */
function fmt_time(?string $iso): string
{
    if (!$iso) {
        return '—';
    }
    $ts = strtotime($iso);
    return $ts ? date('Y-m-d H:i:s', $ts) : e($iso);
}

function url(string $path, array $query = []): string
{
    return $path . ($query ? ('?' . http_build_query($query)) : '');
}

function old(string $key, $default = '')
{
    return $_GET[$key] ?? $default;
}
