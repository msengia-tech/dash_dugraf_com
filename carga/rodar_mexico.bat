@echo off
REM Roda SO a carga do Mexico (JetAccess/MxApp) para o painel. Nao acessa o Senior do Brasil,
REM entao funciona com o servidor da matriz desligado (ex.: ferias coletivas) e sem VPN.
REM Antes: salve os relatorios mais novos na pasta MX_PASTA (padrao: a pasta "mexico").
REM Duplo clique para rodar. O resultado fica no carga.log.
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" "%~dp0carga_mexico.py" %*
set RESULTADO=%ERRORLEVEL%
if "%RESULTADO%"=="0" (echo Pronto: Mexico atualizado no painel.) else (echo A carga do Mexico falhou. Veja o carga.log.)
pause
exit /b %RESULTADO%
