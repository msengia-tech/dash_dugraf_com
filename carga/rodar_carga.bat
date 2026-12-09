@echo off
REM Roda a carga do Senior para o painel. Usado pelo Agendador de Tarefas do Windows.
REM Se falhar (ex.: VPN desligada), tenta de novo ate 3 vezes, a cada 10 minutos.
cd /d "%~dp0"
for /L %%i in (1,1,3) do (
  "%~dp0venv\Scripts\python.exe" "%~dp0carga_senior.py" %*
  if not errorlevel 1 exit /b 0
  echo Falhou. Nova tentativa em 10 minutos...
  timeout /t 600 /nobreak >nul
)
exit /b 1
