<?php
declare(strict_types=1);

namespace App\Core;

/**
 * API client layer — the ONLY way the PHP app reaches Python services. PHP never
 * touches ClickHouse; all event/alert/correlation/connector data comes through
 * python-api, and file uploads are proxied to python-ingest. Each request carries
 * the internal service token plus the signed user-context headers python-api
 * trusts (architecture.md §7). Failures degrade gracefully so a page can render
 * an empty state instead of a 500.
 */
final class ApiClient
{
    private string $apiBase;
    private string $ingestBase;
    private string $token;

    public function __construct()
    {
        $this->apiBase = rtrim((string) config('python_api_url'), '/');
        $this->ingestBase = rtrim((string) config('python_ingest_url'), '/');
        $this->token = (string) config('internal_token');
    }

    public function get(string $path, array $query = []): array
    {
        return $this->request('GET', $this->apiBase . $path . ($query ? '?' . http_build_query($query) : ''));
    }

    /** Fetch a raw (non-JSON) body, e.g. a CSV export. Returns [ok,status,body,content_type]. */
    public function getRaw(string $path): array
    {
        $ch = curl_init($this->apiBase . $path);
        curl_setopt_array($ch, [
            CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 60,
            CURLOPT_HTTPHEADER => $this->headers(false),
        ]);
        $raw = curl_exec($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $ctype = (string) curl_getinfo($ch, CURLINFO_CONTENT_TYPE);
        curl_close($ch);
        return ['ok' => $status >= 200 && $status < 300, 'status' => $status,
                'body' => $raw === false ? '' : (string) $raw, 'content_type' => $ctype];
    }

    public function post(string $path, array $body = []): array
    {
        return $this->request('POST', $this->apiBase . $path, $body);
    }

    public function put(string $path, array $body = []): array
    {
        return $this->request('PUT', $this->apiBase . $path, $body);
    }

    public function delete(string $path): array
    {
        return $this->request('DELETE', $this->apiBase . $path);
    }

    /** Proxy a file upload straight to python-ingest (preserves the day-one workflow). */
    public function uploadFile(string $tmpPath, string $filename): array
    {
        $ch = curl_init($this->ingestBase . '/api/v1/ingest/upload');
        $post = ['file' => new \CURLFile($tmpPath, 'application/octet-stream', $filename)];
        curl_setopt_array($ch, [
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => $post,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 120,
            CURLOPT_HTTPHEADER => $this->headers(false),
        ]);
        return $this->finish($ch);
    }

    private function request(string $method, string $url, ?array $body = null): array
    {
        $ch = curl_init($url);
        $opts = [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 30,
            CURLOPT_HTTPHEADER => $this->headers(true),
        ];
        if ($body !== null) {
            $opts[CURLOPT_POSTFIELDS] = json_encode($body);
        }
        curl_setopt_array($ch, $opts);
        return $this->finish($ch);
    }

    private function headers(bool $json): array
    {
        $user = Auth::user();
        $headers = [
            'X-Internal-Token: ' . $this->token,
            'X-Tenant-Id: ' . ($user['tenant_id'] ?? config('default_tenant_id')),
            'X-User-Id: ' . ($user['user_id'] ?? ''),
            'X-Role: ' . ($user['role'] ?? 'analyst'),
            'X-User-Email: ' . ($user['email'] ?? ''),
        ];
        if ($json) {
            $headers[] = 'Content-Type: application/json';
        }
        return $headers;
    }

    private function finish($ch): array
    {
        $raw = curl_exec($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $err = curl_error($ch);
        curl_close($ch);
        if ($raw === false) {
            return ['ok' => false, 'status' => 0, 'data' => [], 'error' => $err ?: 'connection failed'];
        }
        $data = json_decode((string) $raw, true);
        return [
            'ok' => $status >= 200 && $status < 300,
            'status' => $status,
            'data' => is_array($data) ? $data : [],
            'error' => $status >= 400 ? (($data['detail'] ?? null) ?: "HTTP {$status}") : null,
        ];
    }
}
