@echo off
REM Agenda a carga do painel de hora em hora, das 8h as 18h, de segunda a sexta.
REM Rode UMA vez (duplo clique). Depois apague no Agendador de Tarefas as tarefas antigas
REM "Dugraf Carga 11h50" e "Dugraf Carga 17h30" (veja o LEIA-ME).
schtasks /Create /TN "Dugraf Carga horaria" /TR "%~dp0rodar_carga.bat" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 08:00 /RI 60 /DU 10:01 /F
echo.
schtasks /Query /TN "Dugraf Carga horaria" /FO LIST
echo.
echo Pronto. A carga roda de hora em hora, das 8h as 18h, de segunda a sexta.
pause
