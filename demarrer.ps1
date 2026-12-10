# Demarrage rapide sous Windows (PowerShell)
#   clic droit sur le fichier > "Executer avec PowerShell"
#   ou dans un terminal : powershell -ExecutionPolicy Bypass -File .\demarrer.ps1

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot
$env:PYTHONPATH = "src"

Write-Host "`n[1/4] Installation des dependances" -ForegroundColor Cyan
python -m pip install -q -r requirements.txt

Write-Host "`n[2/4] Generation du corpus de demonstration" -ForegroundColor Cyan
python -m rpqs_ia.make_samples

Write-Host "`n[3/4] Production des fiches de diagnostic" -ForegroundColor Cyan
python -m rpqs_ia fiche (Get-ChildItem data\samples\*.pdf | ForEach-Object { $_.FullName })

Write-Host "`n[4/4] Tests" -ForegroundColor Cyan
python -m pytest tests -q

Write-Host "`nTermine. Les fiches sont dans le dossier out\" -ForegroundColor Green
Write-Host "Demonstrateur : streamlit run app\streamlit_app.py" -ForegroundColor Green
