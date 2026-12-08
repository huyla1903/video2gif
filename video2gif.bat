@rem @title        video2gif (launcher)
@rem @version      0.2.0
@rem @author       La Gia Huy
@rem @since        2026-10-05
@rem @updated      2026-12-08
@rem @engine       Windows batch (cmd.exe)
@rem @target       Windows; Python 3, ffmpeg
@rem @about        Drop .mov/.mp4 files on it: asks for a size limit, frame rate and
@rem               colors, then runs video2gif.py. Blank fps/colors = auto.
@rem @changelog    0.1.0  first version: asks for a size limit
@rem               0.2.0  also asks for frame rate (auto / source / number) and colors
@rem                      (auto / number)
@rem
@echo off
setlocal

rem Make sure ffmpeg/ffprobe and the installed Python are reachable regardless
rem of what's on the normal user PATH.
set "PATH=C:\ffmpeg\bin;%LOCALAPPDATA%\Microsoft\WindowsApps;%PATH%"

if "%~1"=="" (
    echo Drag and drop one or more .mov / .mp4 files onto this .bat file to convert them to GIF.
    pause
    exit /b
)

echo.
echo   Size limit : KB, e.g. 1000 = 1 MB, 10000 = 10 MB. Blank = no limit.
echo   Frame rate : blank = auto - lowered to fit the size limit, source fps if no limit
echo                S     = keep the source fps
echo                number, e.g. 25 or 12.5 = fixed fps
echo   Colors     : blank = auto - 256, lowered only if needed to fit the size limit
echo                number 2-256 = fixed palette size
echo   With a size limit, whatever is on auto is lowered to fit:
echo     fps auto + colors auto   = fps lowered first, then colors
echo     fps fixed + colors auto  = colors lowered
echo     fps auto + colors fixed  = fps lowered
echo.

set "MAXKB="
set "FPS="
set "COLORS="
set /p "MAXKB=Size limit in KB: "
set /p "FPS=Frame rate [auto]: "
set /p "COLORS=Colors [auto]: "

set "OPTS="
if defined MAXKB set "OPTS=%OPTS% --max-kb %MAXKB%"
if defined FPS set "OPTS=%OPTS% --fps %FPS%"
if defined COLORS set "OPTS=%OPTS% --colors %COLORS%"

python "%~dp0video2gif.py" %OPTS% %*

echo.
echo Done.
pause
