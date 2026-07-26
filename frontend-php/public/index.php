<?php
declare(strict_types=1);

/** Front controller. Serve with:  php -S 0.0.0.0:8080 -t frontend-php/public  */

require dirname(__DIR__) . '/bootstrap.php';

use App\Core\Request;

/** @var App\Core\Router $router */
$router = require BASE_PATH . '/routes.php';
$router->dispatch(Request::capture());
