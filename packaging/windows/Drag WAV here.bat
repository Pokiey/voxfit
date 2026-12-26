@echo off
rem VoxFit drag-and-drop launcher (Windows portable ZIP).
rem Drop one or more WAV, FLAC or MP3 files onto this file. Each report is saved
rem next to the audio as "<file name> (VoxFit report).html" and opens in your browser.
rem Double-click it to pick files in a standard Open dialog. It runs: voxfit.exe drop
rem Detection is identical to: voxfit.exe check FILE --visual REPORT.html
rem Every path ends with a message and "pause". Problems go to VoxFit-log.txt here
rem (or in %%TEMP%% if this folder is read-only).
setlocal EnableExtensions DisableDelayedExpansion
set "VOXFIT_LAUNCHER=%~f0"
set "VOXFIT_EXE=%~dp0voxfit.exe"
set "VOXFIT_LOG=%~dp0VoxFit-log.txt"
set "VOXFIT_RC=1"
title VoxFit
rem Read the raw command line so that file names with & ^ %% ! stay intact.
setlocal EnableDelayedExpansion
set "VOXFIT_CMDLINE=!cmdcmdline!"
2>nul (>>"!VOXFIT_LOG!" echo(!date! !time! launcher started: !VOXFIT_CMDLINE!) && goto logged
set "VOXFIT_LOG=!TEMP!\VoxFit-log.txt"
2>nul (>>"!VOXFIT_LOG!" echo(!date! !time! launcher started: !VOXFIT_CMDLINE!)
:logged
if not exist "!VOXFIT_EXE!" goto missing
if /i "!VOXFIT_CMDLINE:/c =!"=="!VOXFIT_CMDLINE!" goto typed
"!VOXFIT_EXE!" drop
set "VOXFIT_RC=!errorlevel!"
2>nul (>>"!VOXFIT_LOG!" echo(!date! !time! voxfit.exe drop exit code !VOXFIT_RC!)
if "!VOXFIT_RC!"=="0" goto done
if "!VOXFIT_RC!"=="1" goto done
if "!VOXFIT_RC!"=="2" goto done
if "!VOXFIT_RC!"=="3" goto done
goto failed

:done
echo.
pause
rem "exit" (not "exit /b") stops cmd.exe from running text after an unquoted & in a file name.
exit !VOXFIT_RC!

:typed
rem Started from an open Command Prompt: use the typed arguments.
endlocal
set "VOXFIT_CMDLINE="
"%VOXFIT_EXE%" drop %*
exit /b

:failed
rem Delayed expansion is still on here: use !var! so paths with & or ! stay literal.
echo.
echo  voxfit.exe could not run (exit code !VOXFIT_RC!).
echo  Windows security or an antivirus program may have blocked it.
echo  Details: !VOXFIT_LOG!
set "VOXFIT_WHY=failed"
goto zh

:missing
2>nul (>>"!VOXFIT_LOG!" echo(!date! !time! voxfit.exe not found next to the launcher)
echo.
echo  voxfit.exe was not found next to this launcher.
echo  Please right-click the ZIP file and choose "Extract All..." first,
echo  then open the extracted "voxfit" folder and drop your WAV onto
echo  "Drag WAV here.bat" there. Do not run it from inside the ZIP window.
set "VOXFIT_WHY=missing"
goto zh

rem Chinese text stays below this line: cmd reads it only after switching to UTF-8.
:zh
chcp 65001 >nul
echo.
goto zh_!VOXFIT_WHY!

:zh_failed
echo  voxfit.exe 无法运行（错误代码 !VOXFIT_RC!）。可能被 Windows 安全中心或杀毒软件拦截。
echo  详细信息见：!VOXFIT_LOG!
goto pause_exit

:zh_missing
echo  找不到 voxfit.exe。请先右键点击 ZIP 文件，选择“全部解压缩...”，
echo  然后打开解压出来的 voxfit 文件夹，把 WAV 拖到里面的 “Drag WAV here.bat” 上。
echo  不要在 ZIP 窗口里直接运行。
goto pause_exit

:pause_exit
echo.
pause
rem "exit" (not "exit /b"): see the note at :done about text after an unquoted &.
exit 1
