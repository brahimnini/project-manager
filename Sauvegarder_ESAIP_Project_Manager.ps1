$ErrorActionPreference = 'Stop'

$sourceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$destinations = @(
    "E:\ESAIP-Project-Manager-Backups\$stamp",
    "G:\ESAIP-Project-Manager-Backups\$stamp"
)

foreach ($destination in $destinations) {
    $parent = Split-Path -Parent $destination
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
    Write-Host "Sauvegarde vers $destination ..."
    robocopy $sourceRoot $destination /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ /NFL /NDL /NP
    $robocopyCode = $LASTEXITCODE
    if ($robocopyCode -gt 7) {
        throw "La sauvegarde vers $destination a Ã©chouÃ© (code Robocopy $robocopyCode)."
    }
    @(
        "Application : ESAIP Project Manager"
        "Source : $sourceRoot"
        "Destination : $destination"
        "Date : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
        "Code Robocopy : $robocopyCode"
    ) | Set-Content -LiteralPath (Join-Path $destination 'backup-info.txt') -Encoding UTF8
}

Write-Host 'Les deux sauvegardes sont terminÃ©es.'
