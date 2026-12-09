@echo off
REM Roda a carga do Senior para o painel. Usado pelo Agendador de Tarefas do Windows.
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" "%~dp0carga_senior.py" %*
