<?php
declare(strict_types=1);

/** App config, env-driven, matching docker-compose service names. */
return [
    'python_api_url'    => getenv('PYTHON_API_URL') ?: 'http://python-api:8000',
    'python_ingest_url' => getenv('PYTHON_INGEST_URL') ?: 'http://python-ingest:8000',
    'internal_token'    => getenv('INTERNAL_API_TOKEN') ?: 'dev-only-shared-secret',
    'default_tenant_id' => getenv('DEFAULT_TENANT_ID') ?: '00000000-0000-0000-0000-000000000001',
    'app_name'          => 'Mini UEBA',

    // Real auth is Postgres-backed via python-api (see src/Core/Auth.php).
    // The dev bootstrap login below is DEV-ONLY and gated: set ALLOW_DEV_LOGIN=0
    // to disable it entirely (managed DB users still log in).
    'allow_dev_login' => (getenv('ALLOW_DEV_LOGIN') ?: '1') === '1',
    'dev_user' => [
        'email'     => getenv('DEV_LOGIN_EMAIL') ?: 'analyst@local',
        'password'  => getenv('DEV_LOGIN_PASSWORD') ?: 'ueba',
        'user_id'   => '00000000-0000-0000-0000-0000000000aa',
        'role'      => getenv('DEV_LOGIN_ROLE') ?: 'admin',
        'name'      => 'Local Analyst',
    ],
];
