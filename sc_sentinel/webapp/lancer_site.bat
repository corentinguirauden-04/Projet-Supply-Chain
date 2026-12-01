@echo off
cd /d "%~dp0"
echo Demarrage du serveur local Supply Chain Sentinel sur http://127.0.0.1:8765 ...
start "" "http://127.0.0.1:8765/index.html"

where py >nul 2>&1
if %errorlevel%==0 (
    py -m http.server 8765 --bind 127.0.0.1
    goto :eof
)

where python >nul 2>&1
if %errorlevel%==0 (
    python -m http.server 8765 --bind 127.0.0.1
    goto :eof
)

if exist "C:\Users\coren\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
    "C:\Users\coren\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" -m http.server 8765 --bind 127.0.0.1
    goto :eof
)

echo Python introuvable dans PATH. Ouverture directe du fichier index.html...
start "" "%~dp0index.html"
