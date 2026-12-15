@echo off
setlocal
pushd "%~dp0"
set "KIT=..\..\Compiler"
set "PATH=%CD%\%KIT%\SH_COFF\sh-coff\bin;%PATH%"
set "LIB=%KIT%\SGL_302j\LIB_COFF"
if not exist build\disc mkdir build\disc
python tools\field_bank.py || goto failed
rem Strip the legacy DOS EOF byte before GCC reads the SDK headers.
powershell -NoProfile -ExecutionPolicy Bypass -File tools\kit_headers.ps1 || goto failed
for %%F in (workarea battle tactics expedition campaign sector transit atmosphere phase_field display console typography effects save music terrain_store main) do (
  sh-coff-gcc -m2 -Os -std=gnu99 -fno-builtin -I. -I%KIT%\SGL_302j\INC -c %%F.c -o build\%%F.o || goto failed
)
sh-coff-gcc -m2 -c assets.s -o build/assets.o || goto failed
sh-coff-gcc -m2 -nostartfiles -Wl,--format=coff-sh,-T,../../Compiler/COMMON/nosgl.linker,-e,___Start,--Map,build/game.map build/workarea.o build/battle.o build/tactics.o build/expedition.o build/campaign.o build/sector.o build/transit.o build/atmosphere.o build/phase_field.o build/display.o build/console.o build/typography.o build/effects.o build/save.o build/music.o build/terrain_store.o build/main.o build/assets.o %LIB%\SEGA_SYS.A %LIB%\LIBCD.A %LIB%\LIBSGL.A %LIB%\LIBSND.A %LIB%\LIBMEM.A -o build/game.coff || goto failed
sh-coff-objcopy -O binary build/game.coff build/disc/0.bin || goto failed
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0disc-header.ps1" || goto failed
%KIT%\TOOLS\mkisofs -quiet -sysid "SEGA SATURN" -volid DESERT_STRIKE -generic-boot build\boot.bin -o build/game.iso build/disc || goto failed
powershell -NoProfile -ExecutionPolicy Bypass -File tools\disc_audio.ps1 || goto failed
popd
exit /b 0
:failed
popd
exit /b 1
