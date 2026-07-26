<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Request;

/** Analyst-facing pages: Dashboard, Alerts, Events, Users, Correlation. */
final class InvestigationController extends Controller
{
    /** Lightweight JSON for the client-side live-refresh poller. */
    public function liveSummary(Request $r): void
    {
        $res = $this->api->get('/api/v1/live/summary');
        $this->json($res['ok'] ? $res['data'] : ['error' => $res['error']], $res['ok'] ? 200 : 502);
    }

    public function dashboard(Request $r): void
    {
        $res = $this->api->get('/api/v1/dashboard/summary');
        $this->view('pages/dashboard', ['active' => 'dashboard', 'title' => 'Dashboard',
            'd' => $res['data'], 'error' => $res['error']]);
    }

    public function alerts(Request $r): void
    {
        $muted = $r->input('include_muted') ? '1' : '';
        $q = array_filter(['severity' => $r->input('severity'), 'rule' => $r->input('rule')]);
        $apiQ = $q + ($muted ? ['include_muted' => 'true'] : []);
        $res = $this->api->get('/api/v1/alerts', $apiQ);
        $data = ['alerts' => $res['data']['alerts'] ?? [], 'filters' => $q,
                 'include_muted' => $muted, 'error' => $res['error'], 'isAdmin' => \App\Core\Auth::isAdmin()];
        // Live in-place refresh fetches only the table-body rows fragment.
        if ($r->input('fragment') === 'rows') {
            $this->view('partials/alerts_rows', $data, false);
            return;
        }
        $this->view('pages/alerts', $data + ['active' => 'alerts', 'title' => 'Alerts']);
    }

    /** Mute / delete / restore an alert (async, called by the row actions). */
    public function alertAction(Request $r, string $id): void
    {
        $this->itemAction('alerts', $id, $r);
    }

    private function itemAction(string $kind, string $id, Request $r): void
    {
        $action = (string) $r->input('action');
        $base = '/api/v1/' . $kind . '/' . rawurlencode($id);
        if ($action === 'restore') {
            $res = $this->api->post($base . '/restore');
        } elseif ($action === 'flag') {           // Phase 3: manual incident promotion
            // Always send an OBJECT body ({"note":...}); an empty PHP array would
            // json_encode to a JSON array and fail FlagBody validation (422).
            $res = $this->api->post($base . '/flag', ['note' => $r->input('note') !== null ? (string) $r->input('note') : null]);
        } elseif ($action === 'unflag') {
            $res = $this->api->post($base . '/unflag');
        } elseif (in_array($action, ['muted', 'deleted'], true)) {
            $body = ['action' => $action];
            if ($r->input('reason')) { $body['reason'] = (string) $r->input('reason'); }
            if ($r->input('muted_minutes')) { $body['muted_minutes'] = (int) $r->input('muted_minutes'); }
            $res = $this->api->post($base . '/suppress', $body);
        } else {
            $this->json(['ok' => false, 'error' => 'invalid action'], 400);
            return;
        }
        $this->json(($res['data'] ?: []) + ['ok' => $res['ok'], 'error' => $res['error']],
            $res['ok'] ? 200 : ($res['status'] ?: 400));
    }

    /** Alert evidence drill-down — returned as a fragment for inline expansion. */
    public function alertDetail(Request $r, string $id): void
    {
        $res = $this->api->get('/api/v1/alerts/' . rawurlencode($id));
        $this->view('pages/alert_detail', ['detail' => $res['data'], 'error' => $res['error']], false);
    }

    public function alertDisposition(Request $r, string $id): void
    {
        $res = $this->api->put('/api/v1/alerts/' . rawurlencode($id) . '/disposition',
            ['disposition' => (string) $r->input('disposition', 'acknowledged')]);
        $this->json($res['data'], $res['ok'] ? 200 : 400);
    }

    public function events(Request $r): void
    {
        $muted = $r->input('include_muted') ? '1' : '';
        $q = array_filter([
            'severity' => $r->input('severity'), 'category' => $r->input('category'),
            'source_type' => $r->input('source_type'), 'channel' => $r->input('channel'),
            'q' => $r->input('q'), 'limit' => $r->input('limit', 100),
        ]);
        $apiQ = $q + ($muted ? ['include_muted' => 'true'] : []);
        if ($r->input('flagged')) { $apiQ['flagged'] = 'true'; }
        $res = $this->api->get('/api/v1/events', $apiQ);
        $data = ['events' => $res['data']['events'] ?? [], 'facets' => $res['data']['facets'] ?? [],
                 'filters' => $q, 'include_muted' => $muted, 'error' => $res['error'],
                 'isAdmin' => \App\Core\Auth::isAdmin()];
        if ($r->input('fragment') === 'rows') {
            $this->view('partials/events_rows', $data, false);
            return;
        }
        $this->view('pages/events', $data + ['active' => 'events', 'title' => 'Events']);
    }

    /** Mute / delete / restore an event (async, called by the row actions). */
    public function eventAction(Request $r, string $uid): void
    {
        $this->itemAction('events', $uid, $r);
    }

    /** Quick message drafting (Phase 7) — returns email + WhatsApp drafts as JSON. */
    public function draft(Request $r): void
    {
        $ids = array_values(array_filter(explode(',', (string) $r->input('ids'))));
        $res = $this->api->post('/api/v1/draft', ['ids' => $ids]);
        $this->json(($res['data'] ?: []) + ['ok' => $res['ok']], $res['ok'] ? 200 : ($res['status'] ?: 400));
    }

    /** Bulk mute/delete/restore for a selected set (multi-select bulk actions). */
    public function bulkAction(Request $r): void
    {
        $itemType = $r->input('item_type') === 'alert' ? 'alert' : 'event';
        $action = (string) $r->input('action');
        $ids = array_values(array_filter(explode(',', (string) $r->input('ids'))));
        if (!$ids) { $this->json(['ok' => false, 'error' => 'no ids'], 400); return; }
        if ($action === 'restore') {
            $res = $this->api->post('/api/v1/bulk/restore', ['item_type' => $itemType, 'ids' => $ids]);
        } elseif ($action === 'flag' || $action === 'unflag') {   // Phase 3 bulk incident flag (events)
            $res = $this->api->post('/api/v1/events/bulk-flag', ['ids' => $ids, 'flag' => $action === 'flag']);
        } elseif (in_array($action, ['muted', 'deleted'], true)) {
            $body = ['item_type' => $itemType, 'ids' => $ids, 'action' => $action];
            if ($r->input('reason')) { $body['reason'] = (string) $r->input('reason'); }
            if ($r->input('muted_minutes')) { $body['muted_minutes'] = (int) $r->input('muted_minutes'); }
            $res = $this->api->post('/api/v1/bulk/suppress', $body);
        } else {
            $this->json(['ok' => false, 'error' => 'invalid action'], 400); return;
        }
        $this->json(($res['data'] ?: []) + ['ok' => $res['ok'], 'error' => $res['error']],
            $res['ok'] ? 200 : ($res['status'] ?: 400));
    }

    public function eventDetail(Request $r, string $uid): void
    {
        $res = $this->api->get('/api/v1/events/' . rawurlencode($uid));
        $this->view('pages/event_detail', ['ev' => $res['data'], 'error' => $res['error']], false);
    }

    public function users(Request $r): void
    {
        $type = (string) $r->input('entity_type', 'user');
        $res = $this->api->get('/api/v1/entities', ['entity_type' => $type, 'limit' => 25]);
        $this->view('pages/users', ['active' => 'users', 'title' => 'Users & Entities',
            'entities' => $res['data']['entities'] ?? [], 'entity_type' => $type, 'error' => $res['error']]);
    }

    /** Untyped drilldown (/users/{value}); python-api resolves the entity type. */
    public function userDetail(Request $r, string $user): void
    {
        $res = $this->api->get('/api/v1/entities/' . rawurlencode($user));
        $etype = $res['data']['entity_type'] ?? 'entity';
        $this->view('pages/user_detail', ['active' => 'users', 'title' => ucfirst($etype) . ': ' . $user,
            'u' => $res['data'], 'error' => $res['error']]);
    }

    /** Typed drilldown (/entities/{type}/{value}) — used by entity links so the
     *  host/ip/user type is explicit end-to-end. */
    public function entityDetail(Request $r, string $type, string $value): void
    {
        $res = $this->api->get('/api/v1/entities/' . rawurlencode($type) . '/' . rawurlencode($value));
        $this->view('pages/user_detail', ['active' => 'users', 'title' => ucfirst($type) . ': ' . $value,
            'u' => $res['data'], 'error' => $res['error']]);
    }

    /** Correlation drawer content — the star feature, one click from any event. */
    public function correlation(Request $r): void
    {
        $body = [
            'event_id' => (string) $r->input('event_id', ''),
            'pivots' => array_values(array_filter(explode(',', (string) $r->input('pivots', 'user,ip')))),
            'window_minutes' => (int) $r->input('window_minutes', 5),
            'timeline_bucket_minutes' => (int) $r->input('timeline_bucket_minutes', 0),
        ];
        $res = $this->api->post('/api/v1/correlation', $body);
        $this->view('pages/correlation_fragment', ['c' => $res['data'], 'error' => $res['error'],
            'req' => $body], false);
    }
}
