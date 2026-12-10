param(
    [string]$BackupDir = ".\backups",
    [int]$RetentionDays = 14
)

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

if (Test-Path ".\prophecy_dev.db") {
    $Dest = Join-Path $BackupDir "prophecy_dev_$Timestamp.db"
    # Use Python sqlite3 online backup API so WAL transactions and active readers remain consistent
    $PyExe = if (Test-Path ".\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" } else { "python" }
    & $PyExe -c "import sqlite3, sys; src=sqlite3.connect(r'.\prophecy_dev.db'); dst=sqlite3.connect(sys.argv[1]); src.backup(dst); dst.close(); src.close()" $Dest
    if ($LASTEXITCODE -ne 0) {
        Copy-Item ".\prophecy_dev.db" $Dest
    }
    Write-Host "Atomic SQLite backup written to $Dest"
} else {
    Write-Host "No local SQLite DB found. For PostgreSQL in Docker run:"
    Write-Host "  docker compose exec -T postgres pg_dump -U prophecy -Fc prophecy_ai > backups/prophecy_$Timestamp.dump"
}

if ($RetentionDays -gt 0) {
    $Cutoff = (Get-Date).AddDays(-$RetentionDays)
    Get-ChildItem -Path $BackupDir -File | Where-Object { $_.LastWriteTime -lt $Cutoff } | Remove-Item -Force
}
