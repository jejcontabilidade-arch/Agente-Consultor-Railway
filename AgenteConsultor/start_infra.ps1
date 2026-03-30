# Script para Iniciar Infraestrutura Docker (Evolution API + Postgres + Redis)

Write-Host "--- Iniciando Infraestrutura Agente Consultor ---" -ForegroundColor Cyan

# Verifica se o Docker está rodando
if (!(docker info 2>$null)) {
    Write-Host "ERRO: O Docker não parece estar rodando. Por favor, inicie o Docker Desktop primeiro." -ForegroundColor Red
    exit
}

# Sobe os containers
Write-Host "Subindo containers..." -ForegroundColor Yellow
docker compose up -d

# Aguarda a API estar pronta
Write-Host "Aguardando Evolution API estar pronta em http://localhost:8081..." -ForegroundColor Yellow
$maxRetries = 20
$retryCount = 0
$ready = $false

while ($retryCount -lt $maxRetries -and -not $ready) {
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:8081" -Method Get -TimeoutSec 2 -UseBasicParsing
        if ($response.StatusCode -eq 200 -or $response.StatusCode -eq 404) {
            $ready = $true
        }
    } catch {
        $retryCount++
        Start-Sleep -Seconds 3
        Write-Host "Tentativa $retryCount/$maxRetries..."
    }
}

if ($ready) {
    Write-Host "`n✅ SUCCESS: Infraestrutura Docker está OPERACIONAL!" -ForegroundColor Green
    Write-Host "Acesse o Manager (Se configurado) ou use o Dashboard do Bot para conectar." -ForegroundColor Green
} else {
    Write-Host "`n❌ AVISO: A API demorou para responder. Verifique os logs com 'docker compose logs -f evolution_api'." -ForegroundColor Yellow
}
