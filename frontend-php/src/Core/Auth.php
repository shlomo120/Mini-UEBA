<?php
declare(strict_types=1);

namespace App\Core;

/**
 * Session-based auth scaffolding. PHP owns authentication and RBAC (architecture
 * §7): it authenticates the user, then passes tenant/user/role to python-api.
 *
 * The dev provider (attempt()) validates against config('dev_user') so the app
 * runs with zero DB setup. For production, replace attempt() with a Postgres
 * lookup (users table, password_hash / password_verify) — the session shape and
 * everything downstream stay identical.
 */
final class Auth
{
    public static function start(): void
    {
        if (session_status() !== PHP_SESSION_ACTIVE) {
            session_set_cookie_params(['httponly' => true, 'samesite' => 'Lax']);
            session_start();
        }
    }

    public static function check(): bool
    {
        return isset($_SESSION['user']);
    }

    public static function user(): ?array
    {
        return $_SESSION['user'] ?? null;
    }

    public static function isAdmin(): bool
    {
        return (self::user()['role'] ?? '') === 'admin';
    }

    public static function attempt(string $email, string $password): bool
    {
        // Primary: real Postgres-backed auth via python-api (BFF boundary; php-web
        // has no DB driver). Managed users created in the admin UI log in here.
        $res = (new ApiClient())->post('/api/v1/auth/login', [
            'email' => $email, 'password' => $password,
        ]);
        if ($res['ok'] && !empty($res['data']['user_id'])) {
            $d = $res['data'];
            $_SESSION['user'] = [
                'email' => $d['email'], 'name' => $d['display_name'] ?? $d['email'],
                'user_id' => $d['user_id'], 'role' => $d['role'] ?? 'analyst',
                'tenant_id' => $d['tenant_id'] ?? config('default_tenant_id'),
            ];
            session_regenerate_id(true);
            return true;
        }
        // Optional dev bootstrap login — dev-only, disabled by ALLOW_DEV_LOGIN=0.
        if (config('allow_dev_login')) {
            $dev = config('dev_user');
            if ($email === $dev['email'] && hash_equals($dev['password'], $password)) {
                $_SESSION['user'] = [
                    'email' => $dev['email'], 'name' => $dev['name'],
                    'user_id' => $dev['user_id'], 'role' => $dev['role'],
                    'tenant_id' => config('default_tenant_id'),
                ];
                session_regenerate_id(true);
                return true;
            }
        }
        return false;
    }

    public static function logout(): void
    {
        $_SESSION = [];
        if (session_status() === PHP_SESSION_ACTIVE) {
            session_destroy();
        }
    }

    /** CSRF token for state-changing forms. */
    public static function csrf(): string
    {
        if (empty($_SESSION['csrf'])) {
            $_SESSION['csrf'] = bin2hex(random_bytes(16));
        }
        return $_SESSION['csrf'];
    }

    public static function checkCsrf(?string $token): bool
    {
        return !empty($_SESSION['csrf']) && is_string($token) && hash_equals($_SESSION['csrf'], $token);
    }
}
