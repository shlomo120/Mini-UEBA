# PHP Product UI

The first real application UI — an evolution of the standalone Mini UEBA, not a
generic SIEM. Server-rendered PHP (fast first paint, low cognitive load) over
`python-api`, with light JS only for progressive enhancement.

## Architecture
```
frontend-php/
  public/index.php        front controller (Apache mod_rewrite -> here)
  public/assets/          app.css (dark theme), app.js (drawer, drill-down, CSV)
  bootstrap.php           autoload + config + session
  config.php              env-driven (python-api URL, internal token, dev login)
  routes.php              route table (analyst vs admin, admin-gated)
  src/Core/               Router, Request, View, ApiClient, Auth, Autoload
  src/Controllers/        Auth / Investigation / Admin
  src/helpers.php         e(), severity_pill(), health_badge(), fmt_time(), ...
  templates/              layout + pages + partials (plain PHP)
```

**BFF boundary.** `ApiClient` is the only path to Python — PHP never touches
ClickHouse. Every call carries the internal token + `X-Tenant-Id/X-User-Id/X-Role`
(architecture §7). File uploads proxy to `python-ingest`; everything else to
`python-api`. Failures degrade to empty states, never a 500.

## Pages
Investigate: **Dashboard, Alerts, Events, Users** (+ user detail). Data:
**File imports, Reports**. Operate (admin-gated): **Connectors, Source health,
Detection settings**. Plus the **Correlation drawer** (global, one click from any
event or alert-evidence row).

## Routing
`routes.php` maps `(METHOD, /pattern)` → `[Controller, action]`. The Router
centralizes auth: every route except `/login` requires a session; routes flagged
`admin` require the admin role (operational pages). `{param}` segments pass to the
action. Fragment routes (`/alerts/{id}/detail`, `/events/{uid}/detail`,
`/correlation`) return partial HTML for inline expansion / the drawer.

## API client layer
`ApiClient::get/post/put/delete` (JSON) + `uploadFile` (multipart → ingest). Each
returns `['ok','status','data','error']`. Controllers pass `data` to templates and
surface `error` as a dismissible banner.

## Auth scaffolding
`Auth` is session-based. `Auth::attempt()` now authenticates **primarily against
Postgres via python-api** (`POST /api/v1/auth/login`, PBKDF2) — managed users
created in User management log in here. A **dev bootstrap login** remains as a
gated fallback (`ALLOW_DEV_LOGIN=1`, `analyst@local` / `ueba`, admin role) so the
app runs with zero setup. Failed logins are rate-limited/locked out server-side
(anti-enumeration; admins clear a lockout via **Unlock sign-in**). The session
carries `email` too, sent as `X-User-Email` so admin audit rows attribute a real
actor. CSRF tokens guard every state-changing form (`Auth::csrf()` / `checkCsrf()`).

## UI state handling
Deliberately minimal — the opposite of an SPA:
- **Filters live in the URL query string** (`/events?category=Authentication&q=jsmith`).
  Shareable, back-button-friendly, no client store to keep in sync.
- **The only client-side state** is the current correlation context (anchor +
  pivots + window) in `app.js`, so the drawer's pivot chips and window selector
  work without a round-trip to rebuild the request.
- **Drill-down and the drawer fetch server-rendered fragments** (same templates,
  no client-side rendering), so there's one source of truth for markup.
- No global JS framework, no build step.

## Reusable components
- `severity_pill()` / `health_badge()` / `role_badge()` / `category_pill()` — the
  original tool's color language (category pill colors from
  `log-anomaly-detector-palette.html`).
- `partials/entity_table` — top-entity lists (dashboard + users).
- `.tbl.expandable` + `UEBA.toggleDetail` — any table row expands to a fragment.
- `.tabnav` — segmented pill nav (Users & Entities: Users/Hosts/IPs).
- `.filterbar` / `.toolbar` — consistent filter/search/export header.
- `.bulk-bar` + selection Set — multi-select action bar.
- `UEBA.modal()` — reusable modal shell (drafting + the per-rule settings popup).
- `.grid-form` / `.acct-head` — labeled form grid + account header (user mgmt).
- The correlation drawer — shared shell in `layout.php`, content from
  `correlation_fragment`.
- `partials/connector_type_fields` — per-source connector fields.

## Current interactions (analyst/admin)
- **Live in-place updates:** Alerts/Events poll `/live/summary` and refresh only
  the table body via `UEBA.refreshRows` (single channel, loop-proof); an indicator
  shows **live / reconnecting / paused** + "updated Xs ago". Filters, sort, expanded
  rows, **selection**, and scroll are preserved across updates.
- **Multi-select + bulk actions:** per-row checkboxes + select-all; a bulk bar
  offers **Correlate / Flag incident / Mute / Delete / Draft message** for the
  selected set. Delete is admin-only + confirmed; both delete and mute are audited.
- **Delete vs mute:** distinct — delete hides an item from all views (evidence
  preserved, admin, restorable); mute hides from default views and is reversible
  ("Show muted" toggle).
- **Manual incident promotion:** a **Flag** action marks an event an *Incident*
  (reversible), badged in the list + detail; filter with "Incidents only".
- **Quick message drafting:** a **Draft message** action (single event, the event
  detail, or a selection) opens a modal with **Email** and **WhatsApp** tabs — a
  scope-applied, correlation-aware summary; editable + copy-only (no send).
- **Detection settings popup:** each rule row has a **⚙ Edit** popup rendering that
  rule's fields, including rule-specific ones (A2 off-hours window, P1 escalation
  window); saved per-rule and applied by the worker.
- **Theme:** a topbar switch toggles **dark / light** (`data-theme` on `<html>`,
  persisted in `localStorage`, applied before paint). Micro-interactions respect
  `prefers-reduced-motion`.

## Preserving the Mini UEBA feel
- Severity pills, category/source/channel filter dropdowns, CSV export, and
  evidence drill-down are all preserved.
- **Correlation stays one click**: every event row and every alert-evidence row
  has a "Correlate" button that opens the drawer instantly.
- Dashboard shows only investigation-relevant widgets (top risks, suspicious
  users/hosts, source health, recent detections, ingestion status) — no vanity
  charts, no widget builder.
- Operational pages (connectors/health/settings) are visually and navigationally
  separated from the analyst flow.

## Responsiveness
- Desktop-first (analyst tool), but fully usable narrower: at ≤900px the sidebar
  collapses behind a hamburger, the two-column grid stacks to one, and wide
  tables scroll horizontally (`overflow-x`).
- The correlation drawer is `max-width:92vw` so it works on tablets/phones.
- All interactive targets are real buttons/links (keyboard/AT friendly); `Esc`
  closes the drawer.

## Run
```bash
# with the stack (docker compose up) — served at http://localhost:8080
# or standalone against a running python-api:
cd frontend-php && PYTHON_API_URL=http://localhost:8001 php -S 0.0.0.0:8080 -t public
```
