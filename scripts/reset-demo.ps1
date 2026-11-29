[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param()
$composeFile = Join-Path (Split-Path -Parent $PSScriptRoot) 'docker-compose.yml'
if ($PSCmdlet.ShouldProcess($composeFile, 'Delete this Compose project database volume and recreate fictional demo data')) {
    docker compose -f $composeFile down --volumes
    if ($LASTEXITCODE -ne 0) { throw 'Reset failed while stopping the project.' }
    docker compose -f $composeFile up -d --build
    if ($LASTEXITCODE -ne 0) { throw 'Startup failed after reset.' }
}
