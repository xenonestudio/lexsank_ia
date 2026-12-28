<?php
declare(strict_types=1);
// LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
// Creado: 2026-12-28 | Editado: 2026-12-28

require_once __DIR__ . '/src/Db.php';
require_once __DIR__ . '/src/Security.php';

use LexaiMirror\Db;
use LexaiMirror\Security;

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header('Referrer-Policy: no-referrer');
header('Cache-Control: no-store, private');

/**
 * @param array<string, mixed>|null $data
 * @param array<string, mixed>|null $error
 * @param array<string, mixed>|null $meta
 */
function respond(int $httpStatus, bool $ok, ?array $data = null, ?array $error = null, ?array $meta = null): never
{
    http_response_code($httpStatus);
    $body = ['ok' => $ok, 'data' => $data];
    if ($meta !== null) {
        $body['meta'] = $meta;
    }
    if ($error !== null) {
        $body['error'] = $error;
    }
    echo json_encode($body, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

/** @return array<string, mixed> */
function readJsonBody(): array
{
    $raw = file_get_contents('php://input');
    if ($raw === false || trim($raw) === '') {
        return [];
    }
    if (strlen($raw) > 262144) {
        respond(413, false, null, ['code' => 'PAYLOAD_TOO_LARGE', 'message' => 'Body excede 256 KB.']);
    }
    $decoded = json_decode($raw, true, 16);
    if (!is_array($decoded)) {
        respond(400, false, null, ['code' => 'INVALID_JSON', 'message' => 'JSON inválido.']);
    }
    return $decoded;
}

$configFile = __DIR__ . '/config.local.php';
if (!is_file($configFile)) {
    respond(500, false, null, ['code' => 'CONFIG_MISSING', 'message' => 'Espejo sin configurar.']);
}
/** @var array<string, string> $config */
$config = require $configFile;

$method = strtoupper($_SERVER['REQUEST_METHOD'] ?? 'GET');
$uriPath = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$path = is_string($uriPath) ? rtrim($uriPath, '/') : '';
if ($path === '') {
    $path = '/';
}

$utcNow = gmdate('c');

if ($method === 'GET' && $path === '/') {
    respond(200, true, [
        'service' => 'lexai-ultimate-cpanel-mirror',
        'status' => 'ok',
        'version' => $config['version'] ?? '0.1.0',
        'timestamp' => $utcNow,
    ]);
}

if ($method === 'POST' && $path === '/api/v1/voice/upload') {
    $allowed = [
        (string)($config['cpanel_api_token'] ?? ''),
        (string)($config['mobile_sync_token'] ?? ''),
    ];
    if (!Security::verifyAnyBearer($allowed)) {
        respond(401, false, null, ['code' => 'UNAUTHORIZED', 'message' => 'Token inválido o ausente.']);
    }
    $rawVoiceId = trim((string)($_POST['voice_id'] ?? 'lexsank'));
    $voiceId = preg_replace('/[^a-zA-Z0-9_-]/', '', $rawVoiceId) ?? '';
    if ($voiceId === '' || strlen($voiceId) > 48) {
        respond(422, false, null, ['code' => 'INVALID_VOICE_ID', 'message' => 'voice_id inválido.']);
    }
    $refText = trim(str_replace("\0", '', (string)($_POST['ref_text'] ?? '')));
    if (!isset($_FILES['audio']) || !is_array($_FILES['audio']) || ($_FILES['audio']['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK) {
        respond(400, false, null, ['code' => 'AUDIO_MISSING', 'message' => 'No se recibió el archivo de audio WAV.']);
    }
    $tmpFile = (string)$_FILES['audio']['tmp_name'];
    $size = (int)($_FILES['audio']['size'] ?? 0);
    if ($size <= 44 || $size > 10 * 1024 * 1024) {
        respond(400, false, null, ['code' => 'INVALID_AUDIO_SIZE', 'message' => 'Tamaño de audio inválido (máx 10 MB).']);
    }
    $rawBytes = file_get_contents($tmpFile);
    if ($rawBytes === false || substr($rawBytes, 0, 4) !== 'RIFF' || substr($rawBytes, 8, 4) !== 'WAVE') {
        respond(415, false, null, ['code' => 'INVALID_WAV_MAGIC', 'message' => 'El archivo no es un WAV válido (RIFF/WAVE).']);
    }
    $voicesDir = __DIR__ . '/data/voices';
    if (!is_dir($voicesDir) && !mkdir($voicesDir, 0750, true) && !is_dir($voicesDir)) {
        respond(500, false, null, ['code' => 'STORAGE_ERROR', 'message' => 'No se pudo preparar directorio de voces.']);
    }
    $wavTmp = $voicesDir . '/' . $voiceId . '.wav.tmp';
    $wavFinal = $voicesDir . '/' . $voiceId . '.wav';
    if (file_put_contents($wavTmp, $rawBytes, LOCK_EX) === false) {
        respond(500, false, null, ['code' => 'STORAGE_WRITE_ERROR', 'message' => 'Error al escribir audio WAV.']);
    }
    rename($wavTmp, $wavFinal);

    $meta = [
        'voice_id' => $voiceId,
        'ref_text' => substr($refText, 0, 1000),
        'size_bytes' => strlen($rawBytes),
        'updated_at' => $utcNow,
    ];
    file_put_contents($voicesDir . '/' . $voiceId . '.json', json_encode($meta, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), LOCK_EX);
    respond(201, true, $meta);
}

if ($method === 'GET' && preg_match('#^/api/v1/voice/([a-zA-Z0-9_-]{1,48})$#', $path, $m)) {
    $allowed = [
        (string)($config['cpanel_api_token'] ?? ''),
        (string)($config['mobile_sync_token'] ?? ''),
    ];
    if (!Security::verifyAnyBearer($allowed)) {
        respond(401, false, null, ['code' => 'UNAUTHORIZED', 'message' => 'Token inválido o ausente.']);
    }
    $voiceId = $m[1];
    $voicesDir = __DIR__ . '/data/voices';
    $metaFile = $voicesDir . '/' . $voiceId . '.json';
    $wavFile = $voicesDir . '/' . $voiceId . '.wav';
    if (!is_file($wavFile)) {
        respond(404, false, null, ['code' => 'VOICE_NOT_FOUND', 'message' => 'No hay audio guardado para ese voice_id.']);
    }
    if (($_GET['meta'] ?? '') === '1') {
        $meta = is_file($metaFile) ? json_decode((string)file_get_contents($metaFile), true) : ['voice_id' => $voiceId];
        respond(200, true, is_array($meta) ? $meta : ['voice_id' => $voiceId]);
    }
    header('Content-Type: audio/wav');
    header('Content-Length: ' . filesize($wavFile));
    readfile($wavFile);
    exit;
}

try {
    $db = new Db((string)($config['db_path'] ?? (__DIR__ . '/data/mirror.sqlite3')));
} catch (Throwable $e) {
    respond(503, false, null, ['code' => 'DB_UNAVAILABLE', 'message' => 'Base de datos espejo no disponible.']);
}

if ($method === 'GET' && $path === '/api/v1/health') {
    $dbLatency = $db->pingMs();
    respond(200, true, [
        'ok' => true,
        'status' => 'ok',
        'version' => $config['version'] ?? '0.1.0',
        'environment' => $config['env'] ?? 'production',
        'uptime_sec' => 0.0,
        'timestamp' => $utcNow,
        'checks' => [
            'db' => ['status' => 'ok', 'latency_ms' => $dbLatency, 'detail' => 'sqlite_wal'],
        ],
    ]);
}

if ($method === 'POST' && $path === '/api/v1/sync/heartbeat') {
    if (!Security::verifyBearer((string)($config['cpanel_api_token'] ?? ''))) {
        respond(401, false, null, ['code' => 'UNAUTHORIZED', 'message' => 'Token inválido o ausente.']);
    }
    $body = readJsonBody();
    $nodeName = trim((string)($body['node_name'] ?? 'local'));
    if ($nodeName === '' || !preg_match('/^[a-z0-9_-]{2,32}$/i', $nodeName)) {
        respond(422, false, null, ['code' => 'INVALID_NODE', 'message' => 'node_name inválido.']);
    }
    $status = trim((string)($body['status'] ?? 'ok'));
    if (!in_array($status, ['ok', 'degraded', 'down'], true)) {
        $status = 'ok';
    }
    $stmt = $db->pdo()->prepare(
        'INSERT INTO heartbeats (node_name, status, payload_json, updated_at)
         VALUES (:node, :status, :payload, :updated_at)
         ON CONFLICT(node_name) DO UPDATE SET
            status = excluded.status,
            payload_json = excluded.payload_json,
            updated_at = excluded.updated_at;'
    );
    $stmt->execute([
        ':node' => $nodeName,
        ':status' => $status,
        ':payload' => json_encode($body, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
        ':updated_at' => $utcNow,
    ]);
    respond(200, true, ['node_name' => $nodeName, 'status' => $status, 'updated_at' => $utcNow]);
}

if ($method === 'POST' && $path === '/api/v1/sync/queue') {
    $allowed = [
        (string)($config['cpanel_api_token'] ?? ''),
        (string)($config['mobile_sync_token'] ?? ''),
    ];
    if (!Security::verifyAnyBearer($allowed)) {
        respond(401, false, null, ['code' => 'UNAUTHORIZED', 'message' => 'Token inválido o ausente.']);
    }
    $body = readJsonBody();
    $opId = trim((string)($body['op_id'] ?? ''));
    $entity = trim((string)($body['entity'] ?? ''));
    $operation = trim((string)($body['operation'] ?? 'upsert'));
    $scope = trim((string)($body['visibility_scope'] ?? 'private'));
    $sourceNode = trim((string)($body['source_node'] ?? 'mobile'));
    $payload = $body['payload'] ?? [];

    if ($opId === '' || strlen($opId) > 80 || $entity === '' || strlen($entity) > 64) {
        respond(422, false, null, ['code' => 'INVALID_OP', 'message' => 'op_id y entity son requeridos.']);
    }
    if (!in_array($operation, ['upsert', 'delete'], true) || !Security::isValidScope($scope)) {
        respond(422, false, null, ['code' => 'INVALID_ENUM', 'message' => 'operation o visibility_scope inválido.']);
    }
    if (!in_array($sourceNode, ['local', 'colab', 'cpanel', 'mobile'], true)) {
        respond(422, false, null, ['code' => 'INVALID_SOURCE', 'message' => 'source_node inválido.']);
    }

    $stmt = $db->pdo()->prepare(
        'INSERT OR IGNORE INTO sync_queue
            (op_id, entity, operation, visibility_scope, source_node, payload_json, status, created_at)
         VALUES (:op_id, :entity, :operation, :scope, :source, :payload, :status, :created_at);'
    );
    $stmt->execute([
        ':op_id' => $opId,
        ':entity' => $entity,
        ':operation' => $operation,
        ':scope' => $scope,
        ':source' => $sourceNode,
        ':payload' => json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
        ':status' => 'pending',
        ':created_at' => $utcNow,
    ]);
    $inserted = $stmt->rowCount() > 0;
    respond($inserted ? 201 : 200, true, ['op_id' => $opId, 'queued' => $inserted, 'status' => 'pending']);
}

if ($method === 'GET' && $path === '/api/v1/sync/queue') {
    if (!Security::verifyBearer((string)($config['cpanel_api_token'] ?? ''))) {
        respond(401, false, null, ['code' => 'UNAUTHORIZED', 'message' => 'Token inválido o ausente.']);
    }
    $limit = max(1, min(100, (int)($_GET['limit'] ?? 50)));
    $stmt = $db->pdo()->prepare(
        'SELECT id, op_id, entity, operation, visibility_scope, source_node, payload_json, created_at
         FROM sync_queue
         WHERE status = :status
         ORDER BY id ASC
         LIMIT :lim;'
    );
    $stmt->bindValue(':status', 'pending', PDO::PARAM_STR);
    $stmt->bindValue(':lim', $limit, PDO::PARAM_INT);
    $stmt->execute();
    $rows = $stmt->fetchAll();
    $items = [];
    foreach ($rows as $row) {
        $items[] = [
            'id' => (int)$row['id'],
            'op_id' => (string)$row['op_id'],
            'entity' => (string)$row['entity'],
            'operation' => (string)$row['operation'],
            'visibility_scope' => (string)$row['visibility_scope'],
            'source_node' => (string)$row['source_node'],
            'payload' => json_decode((string)$row['payload_json'], true),
            'created_at' => (string)$row['created_at'],
        ];
    }
    respond(200, true, ['items' => $items], null, ['limit' => $limit, 'total' => count($items)]);
}

if ($method === 'POST' && $path === '/api/v1/sync/ack') {
    if (!Security::verifyBearer((string)($config['cpanel_api_token'] ?? ''))) {
        respond(401, false, null, ['code' => 'UNAUTHORIZED', 'message' => 'Token inválido o ausente.']);
    }
    $body = readJsonBody();
    $opIds = $body['op_ids'] ?? null;
    if (!is_array($opIds) || count($opIds) === 0 || count($opIds) > 100) {
        respond(422, false, null, ['code' => 'INVALID_OP_IDS', 'message' => 'op_ids debe ser lista no vacía (máx 100).']);
    }
    $cleanIds = array_values(array_filter(array_map('strval', $opIds), static fn (string $v): bool => $v !== ''));
    if (count($cleanIds) === 0) {
        respond(422, false, null, ['code' => 'INVALID_OP_IDS', 'message' => 'op_ids inválidos.']);
    }
    $placeholders = implode(',', array_fill(0, count($cleanIds), '?'));
    $stmt = $db->pdo()->prepare(
        "UPDATE sync_queue SET status = 'synced', synced_at = ? WHERE status = 'pending' AND op_id IN ($placeholders);"
    );
    $stmt->execute(array_merge([$utcNow], $cleanIds));
    respond(200, true, ['acked' => $stmt->rowCount()]);
}

respond(404, false, null, ['code' => 'NOT_FOUND', 'message' => 'Ruta no encontrada.']);
