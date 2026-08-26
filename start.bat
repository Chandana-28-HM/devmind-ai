@echo off
echo Starting DevMind AI...

REM Start Backend
start "DevMind Backend" cmd /k ".venv\Scripts\uvicorn app.main:app --port 8000 --reload"

REM Wait a bit for backend to start
timeout /t 3 /nobreak >nul

REM Start Frontend
cd ..\frontend
start "DevMind Frontend" cmd /k "npm run dev"

echo.
echo DevMind AI started!
echo Backend:  http://localhost:8000
echo Frontend: http://localhost:3000
echo.
pause