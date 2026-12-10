@echo off
REM Roda a carga do Senior e a do Mexico para o painel. Usado pelo Agendador de Tarefas do Windows.
REM Senior: se falhar (ex.: VPN desligada), tenta de novo ate 3 vezes, a cada 10 minutos.
cd /d "%~dp0"
set OK=
set RESULTADO=1
for /L %%i in (1,1,3) do (
  if not defined OK (
    "%~dp0venv\Scripts\python.exe" "%~dp0carga_senior.py" %*
    if not errorlevel 1 (
      set OK=1
      set RESULTADO=0
    ) else (
      if %%i LSS 3 (
        echo Falhou. Nova tentativa em 10 minutos...
        timeout /t 600 /nobreak >nul
      )
    )
  )
)
REM Mexico (JetAccess): le o relatorio mais novo da pasta MX_PASTA. Nao precisa de VPN.
REM So roda na carga normal (sem --desde, --teste etc.).
if "%~1"=="" "%~dp0venv\Scripts\python.exe" "%~dp0carga_mexico.py"
exit /b %RESULTADO%
