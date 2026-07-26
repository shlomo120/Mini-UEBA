<?php
declare(strict_types=1);

namespace App\Core;

/** Minimal PSR-4 autoloader for the App\ namespace. */
final class Autoload
{
    public static function register(string $base): void
    {
        spl_autoload_register(static function (string $class) use ($base): void {
            $prefix = 'App\\';
            if (strncmp($class, $prefix, strlen($prefix)) !== 0) {
                return;
            }
            $relative = substr($class, strlen($prefix));
            $file = $base . '/' . str_replace('\\', '/', $relative) . '.php';
            if (is_file($file)) {
                require $file;
            }
        });
    }
}
