@echo off
title WhatsApp Transcritor - servidor
cd /d "%~dp0"
REM Modelos: tiny, base, small, medium, large-v3-turbo (padrao), large-v3
REM set WT_MODEL=small
".venv\Scripts\python.exe" server.py
pause
