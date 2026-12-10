param(
    [string]$BackupDir = ".\backups"
)
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

if (Test-Path ".\prophecy_dev.db") {
    $Dest = Join-Path $BackupDir "prophecy_dev_$Timestamp.db"
    Copy-Item ".\prophecy_dev.db" $Dest
    Write-Host "SQLite backup written to $Dest"
} else {
    Write-Host "No local SQLite DB found. For PostgreSQL, run pg_dump inside Docker: docker compose exec postgres pg_dump -U prophecy prophecy_ai > backups/prophecy_$Timestamp.sql"
}
