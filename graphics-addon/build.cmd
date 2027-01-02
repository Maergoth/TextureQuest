@echo off
setlocal
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq delims=" %%i in (`call "%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find VC\Auxiliary\Build\vcvars64.bat`) do set "VCVARS=%%i"
if not defined VCVARS (echo vcvars64.bat not found & exit /b 1)
call "%VCVARS%" >nul || exit /b 1
cd /d "%~dp0" || exit /b 1
set "OUT=out"
if defined TQ_NATIVE_OUT set "OUT=%TQ_NATIVE_OUT%"
if not exist "%OUT%\obj" mkdir "%OUT%\obj"
set "INCLUDES=/Ideps\reshade\include /Ideps\xxhash /Ideps\libdeflate /Ideps\imgui /Ideps\zstd /I."
set "COMMON=/nologo /Brepro /std:c++20 /O2 /MT /EHsc /W4 /WX /permissive- /DNDEBUG /DUNICODE /D_UNICODE /D_WIN32_WINNT=0x0A00 /DTQ_COMPACT_CACHE %INCLUDES%"
set "DEFLATE=deps\libdeflate\lib\deflate_decompress.c deps\libdeflate\lib\zlib_decompress.c deps\libdeflate\lib\adler32.c deps\libdeflate\lib\utils.c deps\libdeflate\lib\x86\cpu_features.c"
set "C=deps\zstd\common"
set "D=deps\zstd\decompress"
set "ZSTD=%C%\debug.c %C%\entropy_common.c %C%\error_private.c %C%\fse_decompress.c %C%\xxhash.c %C%\zstd_common.c %D%\huf_decompress.c %D%\zstd_ddict.c %D%\zstd_decompress.c %D%\zstd_decompress_block.c"
set "FLAGS=/DZSTD_DISABLE_ASM /D_CRT_SECURE_NO_WARNINGS"
set "LIBS=/link /Brepro user32.lib bcrypt.lib d3d11.lib dxgi.lib"
rc /nologo /fo "%OUT%\compact.res" compact_index.rc || exit /b 1
cl %COMMON% %FLAGS% /showIncludes addon.cpp %DEFLATE% %ZSTD% "%OUT%\compact.res" /Fo"%OUT%\obj\\" /LD /Fe"%OUT%\TextureQuest.addon64" %LIBS% || exit /b 1
if /I "%~1"=="addon" exit /b 0
set "OBJ=%OUT%\obj"
set SOURCES=deflate_decompress zlib_decompress adler32 utils cpu_features debug entropy_common error_private fse_decompress xxhash zstd_common huf_decompress zstd_ddict zstd_decompress zstd_decompress_block
(for %%s in (%SOURCES%) do @echo "%OBJ%\%%s.obj") > "%OUT%\support.rsp"
for %%t in (selfcheck compact_selfcheck stream_selfcheck stream_d3d11_selfcheck regular_material_selfcheck) do (
    cl %COMMON% %%t.cpp @"%OUT%\support.rsp" "%OUT%\compact.res" /Fo"%OUT%\obj\\" /Fe"%OUT%\%%t.exe" %LIBS% || exit /b 1
)
"%OUT%\compact_selfcheck.exe" --index || exit /b 1
echo Build succeeded.
