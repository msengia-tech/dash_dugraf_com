@echo off
REM Copia o historico do SII (2020-2025) para o banco do painel. Rode uma vez.
REM   rodar_historico.bat --teste   (so confere, nao grava)
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" "%~dp0carga_historico.py" %*
