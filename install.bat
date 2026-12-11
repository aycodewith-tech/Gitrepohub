@echo off
REM GitHub Repo Hub - installer for Windows
setlocal enabledelayedexpansion

set "SRC=%~dp0github_repo_hub.py"
set "APP_NAME=GitHub Repo Hub"

if not exist "%SRC%" (
    echo ERROR: github_repo_hub.py not found next to this installer.
    exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: python not found on PATH. Install Python 3.8+ from python.org
    exit /b 1
)

python -c "import tkinter" >nul 2>&1
if errorlevel 1 (
    echo WARNING: tkinter is missing. Reinstall Python with the "tcl/tk" option enabled.
    echo.
)

set "DEST=%LOCALAPPDATA%\GitHubRepoHub"
if not exist "%DEST%" mkdir "%DEST%"
copy /Y "%SRC%" "%DEST%\github_repo_hub.py" >nul

set "VBS=%TEMP%\ghrh_shortcut.vbs"
> "%VBS%" echo Set oWS = WScript.CreateObject("WScript.Shell")
>> "%VBS%" echo sLinkFile = oWS.SpecialFolders("Desktop") ^& "\%APP_NAME%.lnk"
>> "%VBS%" echo Set oLink = oWS.CreateShortcut(sLinkFile)
>> "%VBS%" echo oLink.TargetPath = "%DEST%\github_repo_hub.py"
>> "%VBS%" echo oLink.WorkingDirectory = "%DEST%"
>> "%VBS%" echo oLink.Description = "Browse and install GitHub repositories by category"
>> "%VBS%" echo oLink.Save
cscript //nologo "%VBS%" >nul
del "%VBS%" >nul 2>&1

echo Installed: %DEST%\github_repo_hub.py
echo Shortcut:  Desktop\%APP_NAME%.lnk
echo.
echo Done. Run: python "%DEST%\github_repo_hub.py" --selftest
endlocal
