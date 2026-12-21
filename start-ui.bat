@echo off
setlocal
cd /d "%~dp0"

echo Starting News Video Bot Web UI inside Docker on http://127.0.0.1:8765 ...
docker compose up -d --build web-ui
if errorlevel 1 (
    echo Failed to start Docker container. Please make sure Docker Desktop is running.
    pause
    exit /b 1
)

timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:8765"
echo Web UI is running in Docker (container: news-python-video-bot-ui).
echo To stop it later, run: docker compose stop web-ui
pause
