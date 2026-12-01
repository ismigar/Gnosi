<?php
declare(strict_types=1);
require_once __DIR__.'/common.php';
$language = is_string($_POST['language'] ?? $_GET['language'] ?? null) ? ($_POST['language'] ?? $_GET['language']) : 'ca';
$request = [];
try {
    [$config, $service] = site_public_bootstrap();
    if (($_SERVER['REQUEST_METHOD'] ?? '') === 'GET' && ($_GET['verification'] ?? '') === '1') {
        if (!site_public_json()) {
            header('Allow: GET, POST');
            site_public_response($language, ['error' => 'method'], 405);
        }
        site_public_response($language, ['site_key' => site_turnstile_settings($config)['site_key'] ?? null]);
    }
    $request = site_public_request($config);
    $language = is_string($request['language'] ?? null) ? $request['language'] : 'ca';
    $result = $service->contact($request, (string)($_SERVER['REMOTE_ADDR'] ?? 'unknown'));
    if (!site_public_json() && !empty($result['redirect_path'])) { header('Location: '.$result['redirect_path'], true, 303); exit; }
    site_public_response($language, $result);
} catch (SiteValidation $error) {
    $message = site_public_contact_message($service ?? null, $request, $language, 'required_message', site_public_labels($language)['error']);
    if (!site_public_json()) { http_response_code(422); site_public_contact_retry($service, $language, $request, $message, $config['public_base_url'] ?? '', $config ?? []); }
    site_public_response($language, ['error' => 'validation', 'fields' => $error->fields, 'message' => $message], 422);
} catch (SiteTurnstileRejected|SiteTurnstileUnavailable|SiteContactRateLimited $error) {
    $status = match (true) {
        $error instanceof SiteTurnstileRejected => 422,
        $error instanceof SiteContactRateLimited => 429,
        default => 503,
    };
    $message = site_public_turnstile_message($language, $status);
    if (!site_public_json() && $request) {
        http_response_code($status);
        site_public_contact_retry($service, $language, $request, $message, $config['public_base_url'], $config);
    }
    site_public_response($language, ['error' => 'contact_verification', 'message' => $message], $status);
} catch (InvalidArgumentException $error) {
    $status = http_response_code() >= 400 ? http_response_code() : 422;
    $message = site_public_contact_message($service ?? null, $request, $language, 'failure_message', site_public_labels($language)['error']);
    if (!site_public_json() && isset($service) && $request) { http_response_code($status); site_public_contact_retry($service, $language, $request, $message, $config['public_base_url'] ?? '', $config ?? []); }
    site_public_response($language, ['error' => $error->getMessage(), 'message' => $message], $status);
} catch (Throwable $error) {
    $message = site_public_contact_message($service ?? null, $request, $language, 'failure_message', site_public_labels($language)['unavailable']);
    site_public_response($language, ['error' => 'service_unavailable', 'message' => $message], 503);
}
