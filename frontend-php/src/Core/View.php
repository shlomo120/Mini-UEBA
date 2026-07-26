<?php
declare(strict_types=1);

namespace App\Core;

/** Plain-PHP template renderer with a shared layout. Templates are just .php files. */
final class View
{
    public static function render(string $template, array $data = [], bool $layout = true): string
    {
        $content = self::partial($template, $data);
        if (!$layout) {
            return $content;
        }
        return self::partial('layout', array_merge($data, ['content' => $content]));
    }

    public static function partial(string $template, array $data = []): string
    {
        $file = TEMPLATE_PATH . '/' . $template . '.php';
        if (!is_file($file)) {
            return "<!-- missing template: {$template} -->";
        }
        extract($data, EXTR_SKIP);
        ob_start();
        require $file;
        return (string) ob_get_clean();
    }

    public static function send(string $template, array $data = [], bool $layout = true): void
    {
        echo self::render($template, $data, $layout);
    }

    public static function json($data, int $status = 200): void
    {
        http_response_code($status);
        header('Content-Type: application/json');
        echo json_encode($data);
    }
}
