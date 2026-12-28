<?php
declare(strict_types=1);
// LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
// Creado: 2026-12-28 | Editado: 2026-12-28

namespace LexaiMirror;

use PDO;
use RuntimeException;

final class Db
{
    private PDO $pdo;

    public function __construct(string $dbPath)
    {
        $dir = dirname($dbPath);
        if (!is_dir($dir) && !mkdir($dir, 0750, true) && !is_dir($dir)) {
            throw new RuntimeException('No se pudo crear el directorio de datos.');
        }

        $this->pdo = new PDO('sqlite:' . $dbPath, null, null, [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        ]);
        $this->pdo->exec('PRAGMA journal_mode = WAL;');
        $this->pdo->exec('PRAGMA busy_timeout = 5000;');
        $this->pdo->exec('PRAGMA foreign_keys = ON;');
        $this->initSchema();
    }

    public function pdo(): PDO
    {
        return $this->pdo;
    }

    public function pingMs(): float
    {
        $t0 = hrtime(true);
        $this->pdo->query('SELECT 1;')->fetchColumn();
        return round((hrtime(true) - $t0) / 1_000_000, 2);
    }

    private function initSchema(): void
    {
        $this->pdo->exec(
            "CREATE TABLE IF NOT EXISTS heartbeats (
                node_name TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );"
        );

        $this->pdo->exec(
            "CREATE TABLE IF NOT EXISTS sync_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                op_id TEXT NOT NULL UNIQUE,
                entity TEXT NOT NULL,
                operation TEXT NOT NULL CHECK (operation IN ('upsert', 'delete')),
                visibility_scope TEXT NOT NULL,
                source_node TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'synced')),
                created_at TEXT NOT NULL,
                synced_at TEXT
            );"
        );

        $this->pdo->exec(
            "CREATE INDEX IF NOT EXISTS idx_sync_queue_status_id
                ON sync_queue(status, id ASC);"
        );
    }
}
