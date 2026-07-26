<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\ApiClient;
use App\Core\View;

abstract class Controller
{
    protected ApiClient $api;

    public function __construct()
    {
        $this->api = new ApiClient();
    }

    protected function view(string $template, array $data = [], bool $layout = true): void
    {
        View::send($template, $data, $layout);
    }

    protected function json($data, int $status = 200): void
    {
        View::json($data, $status);
    }

    protected function redirect(string $path): void
    {
        header('Location: ' . $path);
    }
}
