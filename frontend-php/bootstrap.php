<?php
declare(strict_types=1);

/**
 * Bootstrap: autoloader, config, helpers, session. Included by public/index.php.
 * No Composer required — a tiny PSR-4 autoloader keeps the app runnable with
 * just `php -S`. (composer.json is provided for teams that want it.)
 */

define('BASE_PATH', __DIR__);
define('APP_PATH', BASE_PATH . '/src');
define('TEMPLATE_PATH', BASE_PATH . '/templates');

require APP_PATH . '/Core/Autoload.php';
App\Core\Autoload::register(APP_PATH);

$GLOBALS['__config'] = require BASE_PATH . '/config.php';

require APP_PATH . '/helpers.php';

App\Core\Auth::start();
