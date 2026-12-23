@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw NomeBanido.pyw --demo %* & exit /b)
where pythonw >nul 2>nul && (start "" pythonw NomeBanido.pyw --demo %* & exit /b)
echo Falta o Python neste PC. O site dele vai abrir agora.
echo Ao instalar, marque "Add python.exe to PATH". Depois, abra este arquivo de novo.
start "" https://www.python.org/downloads/
pause
