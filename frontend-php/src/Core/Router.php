<?php
declare(strict_types=1);

namespace App\Core;

/**
 * Tiny path router. Routes are (METHOD, /pattern) -> [Controller::class, method].
 * Patterns support {param} segments passed as args to the action.
 * Auth gating is centralized here: everything except /login requires a session,
 * and admin-only paths require the admin role.
 */
final class Router
{
    /** @var array<int, array{method:string, regex:string, params:string[], handler:array, admin:bool}> */
    private array $routes = [];

    public function add(string $method, string $pattern, array $handler, bool $admin = false): void
    {
        $params = [];
        $regex = preg_replace_callback('#\{(\w+)\}#', function ($m) use (&$params) {
            $params[] = $m[1];
            return '([^/]+)';
        }, $pattern);
        $this->routes[] = [
            'method' => strtoupper($method),
            'regex' => '#^' . $regex . '$#',
            'params' => $params,
            'handler' => $handler,
            'admin' => $admin,
        ];
    }

    public function get(string $p, array $h, bool $admin = false): void
    {
        $this->add('GET', $p, $h, $admin);
    }

    public function post(string $p, array $h, bool $admin = false): void
    {
        $this->add('POST', $p, $h, $admin);
    }

    public function dispatch(Request $request): void
    {
        foreach ($this->routes as $route) {
            if ($route['method'] !== $request->method) {
                continue;
            }
            if (!preg_match($route['regex'], $request->path, $matches)) {
                continue;
            }
            // Auth gate.
            if ($request->path !== '/login' && !Auth::check()) {
                header('Location: /login');
                return;
            }
            if ($route['admin'] && !Auth::isAdmin()) {
                http_response_code(403);
                echo View::render('pages/error', ['code' => 403, 'message' => 'Admin access required.'], false);
                return;
            }
            [$class, $action] = $route['handler'];
            $controller = new $class();
            $args = array_slice($matches, 1);
            $controller->$action($request, ...$args);
            return;
        }
        http_response_code(404);
        echo View::render('pages/error', ['code' => 404, 'message' => 'Page not found.'], false);
    }
}
