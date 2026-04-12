@echo off
echo Iniciando o Agente JOTA via PM2...
pm2 start ecosystem.config.js
pm2 save
echo.
echo Processos iniciados com sucesso! Use "pm2 status" ou "pm2 logs" para acompanhar.
pause
