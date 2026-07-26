# frontend-php (php-web)

The product UI — an evolution of the standalone Mini UEBA. Server-rendered PHP
over `python-api` (BFF pattern); PHP never touches ClickHouse. Full walkthrough in
[`docs/php-ui.md`](../docs/php-ui.md); connector onboarding in
[`docs/connector-onboarding.md`](../docs/connector-onboarding.md).

## Pages
Dashboard · Alerts (+ evidence drill-down) · Events (+ raw inspect + one-click
correlate) · Users & Entities (+ per-user timeline) · **Correlation drawer** ·
File imports · Reports · Connectors · Source health · Detection settings.

## Stack
Dependency-free PHP 8 (tiny PSR-4 autoloader, plain templates) — runs with just
`php -S`. `ext-curl` + `ext-json` only. Dark theme matching the original tool.

## Run
```bash
# in the docker stack:  http://localhost:8080  (service php-web)
# standalone:
cd frontend-php && PYTHON_API_URL=http://localhost:8001 \
  PYTHON_INGEST_URL=http://localhost:8002 php -S 0.0.0.0:8080 -t public
```
Dev login: `analyst@local` / `ueba` (see `config.php`; swap `Auth::attempt()` for a
Postgres-backed lookup in production).

## Layout
`public/` (front controller + assets) · `src/Core` (Router, ApiClient, Auth, View)
· `src/Controllers` (Auth / Investigation / Admin) · `templates/` · `routes.php`.
