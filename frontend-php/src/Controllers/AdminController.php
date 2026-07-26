<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Auth;
use App\Core\Request;

/** Operational pages: Connectors, Settings, Reports, File imports, Source health.
 *  Deliberately separate from the analyst flow (admin-gated in routes). */
final class AdminController extends Controller
{
    public function connectors(Request $r): void
    {
        $res = $this->api->get('/api/v1/connectors');
        $this->view('pages/connectors', ['active' => 'connectors', 'title' => 'Connectors',
            'connectors' => $res['data']['connectors'] ?? [], 'error' => $res['error']]);
    }

    /** Phase 1 — integrations overview / onboarding help. */
    public function integrations(Request $r): void
    {
        $res = $this->api->get('/api/v1/connectors');
        $counts = [];
        foreach (($res['data']['connectors'] ?? []) as $c) {
            $t = $c['source_type'] ?? '';
            $counts[$t] = ($counts[$t] ?? 0) + 1;
        }
        $this->view('pages/integrations', ['active' => 'integrations',
            'title' => 'Integrations & data sources', 'counts' => $counts]);
    }

    // URL segment -> (source_type, label). 'wec' maps to the windows_wec source_type.
    private const TYPE_MAP = [
        'syslog' => ['syslog', 'Syslog'], 'snmp' => ['snmp', 'SNMP'],
        'wec' => ['windows_wec', 'Windows WEC'], 'windows_wec' => ['windows_wec', 'Windows WEC'],
        'webhook' => ['webhook', 'Webhook'],
    ];

    /** Phase 2 — dedicated per-type connector management page. */
    public function connectorsByType(Request $r, string $type): void
    {
        [$stype, $label] = self::TYPE_MAP[$type] ?? [$type, ucfirst($type)];
        $res = $this->api->get('/api/v1/connectors');
        $all = $res['data']['connectors'] ?? [];
        $filtered = array_values(array_filter($all, static fn($c) => ($c['source_type'] ?? '') === $stype));
        $this->view('pages/connectors_typed', ['active' => 'integrations',
            'title' => $label . ' integration', 'type' => $stype, 'label' => $label,
            'connectors' => $filtered, 'error' => $res['error']]);
    }

    public function connectorForm(Request $r, string $id = 'new'): void
    {
        $connector = null;
        if ($id !== 'new') {
            $res = $this->api->get('/api/v1/connectors/' . rawurlencode($id));
            $connector = $res['data'];
        }
        $type = (string) $r->input('type', $connector['source_type'] ?? 'webhook');
        $sample = $this->api->get('/api/v1/connectors/sample/' . rawurlencode($type));
        $this->view('pages/connector_form', ['active' => 'connectors',
            'title' => $id === 'new' ? 'New connector' : 'Edit connector',
            'connector' => $connector, 'id' => $id, 'type' => $type,
            'sample' => $sample['data']['payload'] ?? '', 'csrf' => Auth::csrf()]);
    }

    public function connectorSave(Request $r, string $id = 'new'): void
    {
        if (!Auth::checkCsrf($r->input('csrf'))) {
            $this->redirect('/connectors');
            return;
        }
        // Base config from the advanced JSON textarea, then merge the type-specific
        // cfg_* fields over it (config is JSONB — no migration needed).
        $config = json_decode((string) $r->input('config', '{}'), true) ?: [];
        foreach ($r->post as $k => $v) {
            if (strncmp($k, 'cfg_', 4) === 0 && $v !== '') {
                $config[substr($k, 4)] = $v;
            }
        }
        $body = [
            'source_type' => (string) $r->input('source_type', 'webhook'),
            'name' => (string) $r->input('name', ''),
            'label' => $r->input('label') ?: null,
            'vendor' => $r->input('vendor') ?: null,
            'product' => $r->input('product') ?: null,
            'parser_profile_id' => $r->input('parser_profile_id') ?: null,
            'tags' => array_values(array_filter(array_map('trim', explode(',', (string) $r->input('tags', ''))))),
            'rate_limit_per_min' => $r->input('rate_limit_per_min') ? (int) $r->input('rate_limit_per_min') : null,
            'sample_payload' => $r->input('sample_payload') ?: null,
            'config' => $config,
            'enabled' => (bool) $r->input('enabled', true),
            'secret_ref' => $r->input('secret_ref') ?: null,
        ];
        $res = $id === 'new'
            ? $this->api->post('/api/v1/connectors', $body)
            : $this->api->put('/api/v1/connectors/' . rawurlencode($id), $body);
        $this->redirect($res['ok'] ? '/connectors' : '/connectors/' . $id . '/edit');
    }

    public function connectorToggle(Request $r, string $id): void
    {
        $enabled = ((string) $r->input('enabled', '1')) === '1';
        $this->api->post('/api/v1/connectors/' . rawurlencode($id) . '/enabled?enabled=' . ($enabled ? 'true' : 'false'));
        $this->redirect('/connectors');
    }

    /** Test-event: normalize a payload and show the preview inline (no storage). */
    public function testEvent(Request $r): void
    {
        $res = $this->api->post('/api/v1/connectors/test-event', [
            'source_type' => (string) $r->input('source_type', 'webhook'),
            'payload' => (string) $r->input('payload', ''),
            'parser_name' => $r->input('parser_name') ?: null,
        ]);
        $this->view('pages/test_event_result', ['r' => $res['data'], 'error' => $res['error']], false);
    }

    public function internalHealth(Request $r): void
    {
        $res = $this->api->get('/api/v1/internal-health');
        $this->view('pages/internal_health', ['active' => 'platform', 'title' => 'Platform health',
            'components' => $res['data']['components'] ?? [], 'error' => $res['error']]);
    }

    public function sourceHealth(Request $r): void
    {
        $res = $this->api->get('/api/v1/source-health');
        $this->view('pages/source_health', ['active' => 'health', 'title' => 'Source health',
            'sources' => $res['data']['sources'] ?? [], 'error' => $res['error']]);
    }

    public function imports(Request $r): void
    {
        $res = $this->api->get('/api/v1/imports');
        $this->view('pages/imports', ['active' => 'imports', 'title' => 'File imports',
            'jobs' => $res['data']['jobs'] ?? [], 'csrf' => Auth::csrf(), 'error' => $res['error']]);
    }

    public function uploadImport(Request $r): void
    {
        if (!Auth::checkCsrf($r->input('csrf')) || empty($_FILES['file']['tmp_name'])) {
            $this->redirect('/imports');
            return;
        }
        $this->api->uploadFile($_FILES['file']['tmp_name'], $_FILES['file']['name'] ?? 'upload.dat');
        $this->redirect('/imports');
    }

    public function settings(Request $r): void
    {
        $res = $this->api->get('/api/v1/settings/rules');
        $this->view('pages/settings', ['active' => 'settings', 'title' => 'Detection settings',
            'rules' => $res['data']['rules'] ?? [], 'schema' => $res['data']['schema'] ?? [],
            'csrf' => Auth::csrf(), 'saved' => $r->input('saved') === '1', 'error' => $res['error']]);
    }

    /** Phase 6 — persist rule settings; the worker applies them next cycle.
     *  Extra params are parsed generically from the schema keys, so a new setting
     *  needs no controller change. */
    public function settingsSave(Request $r): void
    {
        if (!Auth::checkCsrf($r->input('csrf'))) { $this->redirect('/settings'); return; }
        $enabled = (array) ($r->post['enabled'] ?? []);
        $threshold = (array) ($r->post['threshold'] ?? []);
        $window = (array) ($r->post['window'] ?? []);
        $paramKeys = array_filter(explode(',', (string) $r->input('param_keys', '')));
        $rules = [];
        foreach (array_filter(explode(',', (string) $r->input('rule_codes', ''))) as $code) {
            $params = [];
            foreach ($paramKeys as $k) {
                $arr = (array) ($r->post['p_' . $k] ?? []);
                // present -> raw value (backend coerces/validates); absent -> null (checkbox off / unset)
                $params[$k] = array_key_exists($code, $arr) ? $arr[$code] : null;
            }
            $rules[] = [
                'rule_code' => $code,
                'enabled' => isset($enabled[$code]),
                'threshold' => ($threshold[$code] ?? '') !== '' ? (int) $threshold[$code] : null,
                'window_minutes' => ($window[$code] ?? '') !== '' ? (int) $window[$code] : null,
                'params' => $params,
            ];
        }
        $this->api->put('/api/v1/settings/rules', ['rules' => $rules]);
        $this->redirect('/settings?saved=1');
    }

    /** Save a SINGLE rule from the per-rule popup (includes rule-specific params). */
    public function settingsSaveOne(Request $r): void
    {
        if (!Auth::checkCsrf($r->input('csrf'))) { $this->json(['ok' => false, 'error' => 'csrf'], 403); return; }
        $code = (string) $r->input('rule_code');
        if ($code === '') { $this->json(['ok' => false, 'error' => 'no rule'], 400); return; }
        $params = [];
        foreach ($r->post as $k => $v) {
            if (strpos($k, 'p_') === 0) { $params[substr($k, 2)] = $v; }
        }
        $rule = [
            'rule_code' => $code,
            'enabled' => (string) $r->input('enabled', '1') === '1',
            'threshold' => ($r->input('threshold', '') !== '') ? (int) $r->input('threshold') : null,
            'window_minutes' => ($r->input('window_minutes', '') !== '') ? (int) $r->input('window_minutes') : null,
            'params' => $params,
        ];
        $res = $this->api->put('/api/v1/settings/rules', ['rules' => [$rule]]);
        $this->json(($res['data'] ?: []) + ['ok' => $res['ok']], $res['ok'] ? 200 : ($res['status'] ?: 400));
    }

    public function reports(Request $r): void
    {
        $del = $this->api->get('/api/v1/admin/reports/deliveries', ['limit' => 15]);
        $this->view('pages/reports', ['active' => 'reports', 'title' => 'Reports & exports',
            'deliveries' => $del['data']['deliveries'] ?? [],
            'archive_backend' => $del['data']['archive_backend'] ?? 'unknown',
            'archive_enabled' => $del['data']['archive_enabled'] ?? false,
            'isAdmin' => \App\Core\Auth::isAdmin()]);
    }

    /** Phase 2 — drop a report CSV to object storage (admin), then return to the page. */
    public function reportDeliver(Request $r): void
    {
        $kind = in_array($r->input('kind'), ['alerts', 'events'], true) ? $r->input('kind') : 'alerts';
        $this->api->post('/api/v1/admin/reports/deliver?kind=' . $kind);
        $this->redirect('/reports');
    }

    /** Phase 9 — stream a server-generated CSV export (scope-applied). */
    public function reportDownload(Request $r, string $kind): void
    {
        $kind = in_array($kind, ['alerts', 'events'], true) ? $kind : 'alerts';
        $res = $this->api->getRaw('/api/v1/reports/' . $kind . '.csv');
        if (!$res['ok']) {
            http_response_code(502);
            echo 'export failed';
            return;
        }
        header('Content-Type: text/csv');
        header('Content-Disposition: attachment; filename="' . $kind . '-export.csv"');
        echo $res['body'];
    }

    // --- Phase 3: UI user management + visibility scopes ---

    public function accounts(Request $r): void
    {
        $res = $this->api->get('/api/v1/admin/users');
        $this->view('pages/accounts', ['active' => 'accounts', 'title' => 'User management',
            'users' => $res['data']['users'] ?? [], 'csrf' => Auth::csrf(), 'error' => $res['error']]);
    }

    public function accountCreate(Request $r): void
    {
        if (!Auth::checkCsrf($r->input('csrf'))) { $this->redirect('/accounts'); return; }
        $this->api->post('/api/v1/admin/users', [
            'email' => (string) $r->input('email', ''),
            'display_name' => (string) $r->input('display_name', ''),
            'role' => (string) $r->input('role', 'analyst'),
            'password' => (string) $r->input('password', '') ?: null,
        ]);
        $this->redirect('/accounts');
    }

    public function accountUnlock(Request $r, string $id): void
    {
        if (!Auth::checkCsrf($r->input('csrf'))) { $this->redirect('/accounts'); return; }
        $this->api->post('/api/v1/admin/users/' . rawurlencode($id) . '/unlock');
        $this->redirect('/accounts/' . $id . '/edit');
    }

    public function accountForm(Request $r, string $id): void
    {
        $res = $this->api->get('/api/v1/admin/users/' . rawurlencode($id));
        $this->view('pages/account_form', ['active' => 'accounts', 'title' => 'Edit user',
            'user' => $res['data'], 'id' => $id, 'csrf' => Auth::csrf(), 'error' => $res['error']]);
    }

    public function accountSave(Request $r, string $id): void
    {
        if (!Auth::checkCsrf($r->input('csrf'))) { $this->redirect('/accounts'); return; }
        $this->api->put('/api/v1/admin/users/' . rawurlencode($id), [
            'email' => (string) $r->input('email', ''),
            'display_name' => (string) $r->input('display_name', ''),
            'role' => (string) $r->input('role', 'analyst'),
            'status' => (string) $r->input('status', 'active'),
        ]);
        // Scopes: parse "type=value" lines from the textarea.
        $scopes = [];
        foreach (preg_split('/\r?\n/', (string) $r->input('scopes', '')) as $line) {
            $line = trim($line);
            if ($line === '' || strpos($line, '=') === false) { continue; }
            [$t, $v] = array_map('trim', explode('=', $line, 2));
            if ($t !== '' && $v !== '') { $scopes[] = ['scope_type' => $t, 'scope_value' => $v]; }
        }
        $this->api->post('/api/v1/admin/users/' . rawurlencode($id) . '/scopes', ['scopes' => $scopes]);
        // Optional password reset.
        $pw = (string) $r->input('password', '');
        if ($pw !== '') {
            $this->api->post('/api/v1/admin/users/' . rawurlencode($id) . '/password', ['password' => $pw]);
        }
        $this->redirect('/accounts/' . $id . '/edit');
    }
}
