@echo off
setlocal
echo ===================================================
echo   GapFinder AI - Starting Backend and Frontend
echo ===================================================

if not exist "%~dp0.env" (
    echo [INFO] .env not found, copying from .env.example...
    copy "%~dp0.env.example" "%~dp0.env" >nul
)

if not exist "%~dp0backend\venv\Scripts\activate.bat" (
    echo [ERROR] Python virtual environment not found at backend\venv.
    echo Run: python -m venv backend\venv ^&^& backend\venv\Scripts\pip install -r backend\requirements.txt
    pause
    exit /b 1
)

echo [1/2] Starting FastAPI Backend...
start "GapFinder AI Backend" cmd /k "cd /d "%~dp0" && call backend\venv\Scripts\activate.bat && uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000"

echo [2/2] Starting React Frontend...
start "GapFinder AI Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo GapFinder AI is launching:
echo   Backend:  http://localhost:8000
echo   Swagger:  http://localhost:8000/docs
echo   Frontend: http://localhost:5173
echo.
endlocal
