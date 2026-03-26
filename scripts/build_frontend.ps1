$ErrorActionPreference = "Stop"

Set-Location "$PSScriptRoot\..\frontend"
npm ci
npm run build
