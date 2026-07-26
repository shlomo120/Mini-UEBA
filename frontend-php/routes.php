<?php
declare(strict_types=1);

use App\Controllers\AdminController;
use App\Controllers\AuthController;
use App\Controllers\InvestigationController;
use App\Core\Router;

$router = new Router();

// --- auth ---
$router->get('/login', [AuthController::class, 'loginForm']);
$router->post('/login', [AuthController::class, 'login']);
$router->get('/logout', [AuthController::class, 'logout']);
$router->post('/logout', [AuthController::class, 'logout']);

// --- analyst / investigation (session required) ---
$router->get('/', [InvestigationController::class, 'dashboard']);
$router->get('/live/summary', [InvestigationController::class, 'liveSummary']);
$router->get('/alerts', [InvestigationController::class, 'alerts']);
$router->get('/alerts/{id}/detail', [InvestigationController::class, 'alertDetail']);
$router->post('/alerts/{id}/disposition', [InvestigationController::class, 'alertDisposition']);
$router->post('/alerts/{id}/action', [InvestigationController::class, 'alertAction']);
$router->get('/events', [InvestigationController::class, 'events']);
$router->get('/events/{uid}/detail', [InvestigationController::class, 'eventDetail']);
$router->post('/events/{uid}/action', [InvestigationController::class, 'eventAction']);
$router->post('/bulk/action', [InvestigationController::class, 'bulkAction']);
$router->post('/draft', [InvestigationController::class, 'draft']);
$router->get('/users', [InvestigationController::class, 'users']);
$router->get('/entities/{type}/{value}', [InvestigationController::class, 'entityDetail']);
$router->get('/users/{user}', [InvestigationController::class, 'userDetail']);
$router->get('/correlation', [InvestigationController::class, 'correlation']);

// File imports + reports stay analyst-accessible (the day-one upload workflow).
$router->get('/imports', [AdminController::class, 'imports']);
$router->post('/imports/upload', [AdminController::class, 'uploadImport']);
$router->get('/reports', [AdminController::class, 'reports']);
$router->get('/reports/{kind}/download', [AdminController::class, 'reportDownload']);
$router->post('/reports/deliver', [AdminController::class, 'reportDeliver'], true);

// --- admin / operational (admin role required) ---
// Phase 1 — integrations overview + Phase 2 — dedicated per-type management.
$router->get('/integrations', [AdminController::class, 'integrations'], true);
$router->get('/integrations/{type}', [AdminController::class, 'connectorsByType'], true);

$router->get('/connectors', [AdminController::class, 'connectors'], true);
$router->get('/connectors/new', [AdminController::class, 'connectorForm'], true);
$router->post('/connectors/new', [AdminController::class, 'connectorSave'], true);
$router->get('/connectors/{id}/edit', [AdminController::class, 'connectorForm'], true);
$router->post('/connectors/{id}/save', [AdminController::class, 'connectorSave'], true);
$router->post('/connectors/{id}/toggle', [AdminController::class, 'connectorToggle'], true);
$router->post('/connectors/test-event', [AdminController::class, 'testEvent'], true);

$router->get('/health', [AdminController::class, 'sourceHealth'], true);
$router->get('/platform-health', [AdminController::class, 'internalHealth'], true);   // Phase 4
$router->get('/settings', [AdminController::class, 'settings'], true);
$router->post('/settings/save', [AdminController::class, 'settingsSave'], true);
$router->post('/settings/rule', [AdminController::class, 'settingsSaveOne'], true);

// Phase 3 — user management + scopes.
$router->get('/accounts', [AdminController::class, 'accounts'], true);
$router->post('/accounts/new', [AdminController::class, 'accountCreate'], true);
$router->get('/accounts/{id}/edit', [AdminController::class, 'accountForm'], true);
$router->post('/accounts/{id}/save', [AdminController::class, 'accountSave'], true);
$router->post('/accounts/{id}/unlock', [AdminController::class, 'accountUnlock'], true);

return $router;
