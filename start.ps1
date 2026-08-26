# DevMind AI Startup Script
Write-Host "Starting DevMind AI..." -ForegroundColor Green

# Start Backend
Write-Host "Starting Backend on port 8000..." -ForegroundColor Cyan
Start-Process -NoNewWindow powershell -ArgumentList "-NoExit", "-Command", "cd 'C:\Users\Chandana\devmind-ai\backend'; .venv\Scripts\uvicorn app.main:app --port 8000 --reload"

# Wait for backend
Start-Sleep -Seconds 3

# Start Frontend
Write-Host "Starting Frontend on port 3000..." -ForegroundColor Cyan
Start-Process -NoNewWindow powershell -ArgumentList "-NoExit", "-Command", "cd 'C:\Users\Chandana\devmind-ai\frontend'; npm run dev"

Write-Host "`nDevMind AI started!" -ForegroundColor Green
Write-Host "Backend:  http://localhost:8000" -ForegroundColor Yellow
Write-Host "Frontend: http://localhost:3000" -ForegroundColor Yellow
Write-Host "`nPress any key to exit..." -ForegroundColor Gray
Read-Host