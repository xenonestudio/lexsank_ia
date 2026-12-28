# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
# Arranque local HTTPS (puerto 443) usando certificados Let's Encrypt en ./secrets/ (gitignored)

$ErrorActionPreference = "Stop"
$Cert = ".\secrets\localpc.lexsank.xyz.crt"
$Key  = ".\secrets\localpc.lexsank.xyz.key"
$Port = if ($env:LEXAI_HTTPS_PORT) { $env:LEXAI_HTTPS_PORT } else { "443" }

if (-not (Test-Path $Cert) -or -not (Test-Path $Key)) {
    Write-Error "Faltan certificados TLS en ./secrets/ (localpc.lexsank.xyz.crt y .key)."
    exit 1
}

.\.venv\Scripts\uvicorn.exe app.main:app `
    --host 0.0.0.0 `
    --port $Port `
    --ssl-certfile $Cert `
    --ssl-keyfile $Key
