; Instalador do Nome Banido. Só para o usuário atual, sem pedir administrador.
; O app também roda ele sozinho, em silêncio, quando a atualização muda o Python ou o FFmpeg que vêm junto:
;   /S            sem janela            /ESPERA=N     espera o programa N terminar de fechar
;   /VOLTA=N      reabre o app no fim, na janela N que ficou aberta            /PORTATIL     só troca os arquivos da pasta, sem atalho nem registro
Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "nsDialogs.nsh"

Name "Nome Banido"
OutFile "${SAIDA}"
InstallDir "$LOCALAPPDATA\Programs\Nome Banido"
InstallDirRegKey HKCU "Software\Nome Banido" "Pasta"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "Nome Banido ${VERSAO}"
ShowInstDetails nevershow
VIProductVersion "${VERSAO}.0"
VIAddVersionKey /LANG=1046 "ProductName" "Nome Banido"
VIAddVersionKey /LANG=1046 "FileDescription" "Instalador do Nome Banido"
VIAddVersionKey /LANG=1046 "FileVersion" "${VERSAO}"
VIAddVersionKey /LANG=1046 "ProductVersion" "${VERSAO}"
VIAddVersionKey /LANG=1046 "LegalCopyright" "Uso pessoal"

!define CHAVE "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nome Banido"
!define COMECA "Software\Microsoft\Windows\CurrentVersion\Run"
Var ComLoL
Var Pede
Var Solto
Var Volta
!define MUI_ICON "..\web\nome-banido.ico"
!define MUI_UNICON "..\web\nome-banido.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "lateral.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "lateral.bmp"
!define MUI_WELCOMEPAGE_TITLE "Nome Banido ${VERSAO}"
!define MUI_WELCOMEPAGE_TEXT "Coach pessoal de League of Legends que roda no seu PC.$\r$\n$\r$\nTudo já vem incluído: não precisa de Python nem de administrador. Se você já usava uma versão anterior, o seu histórico e os seus ajustes continuam como estão.$\r$\n$\r$\nClique em Próximo."
!define MUI_FINISHPAGE_RUN "$INSTDIR\NomeBanido.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o Nome Banido agora"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Abrir sozinho sempre que o LoL abrir"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION Nada
!define MUI_FINISHPAGE_TITLE "Pronto"
!define MUI_FINISHPAGE_TEXT "O atalho está na área de trabalho e no menu Iniciar. Deixe o cliente do LoL aberto e conectado: o app encontra a sua conta sozinho."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_PAGE_CUSTOMFUNCTION_SHOW FimAbre
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE FimSai
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

; abrir junto com o LoL: um vigia pequeno, o próprio executável com --vigia, começa com o Windows. O que você escolher aqui também aparece em Ajustes
!macro LIGA
  WriteRegStr HKCU "${COMECA}" "Nome Banido" '"$INSTDIR\NomeBanido.exe" --vigia'
  WriteRegDWORD HKCU "Software\Nome Banido" "ComLoL" 1
  Exec '"$INSTDIR\NomeBanido.exe" --vigia --proxima'
!macroend

Function Nada
FunctionEnd

Function FimAbre
  ${If} $ComLoL = 0
    ${NSD_Uncheck} $mui.FinishPage.ShowReadme
  ${EndIf}
FunctionEnd

Function FimSai
  ${NSD_GetState} $mui.FinishPage.ShowReadme $0
  ${If} $0 = ${BST_CHECKED}
    !insertmacro LIGA
  ${Else}
    DeleteRegValue HKCU "${COMECA}" "Nome Banido"
    WriteRegDWORD HKCU "Software\Nome Banido" "ComLoL" 0
  ${EndIf}
FunctionEnd

; pede para o vigia e para a cópia aberta fecharem antes de trocar os arquivos deles
!macro FECHA
  System::Call 'kernel32::OpenEventW(i 2, i 0, w "Local\NomeBanidoVigiaSai") p .r9'
  ${If} $9 P<> 0
    System::Call 'kernel32::SetEvent(p r9)'
    System::Call 'kernel32::CloseHandle(p r9)'
    Sleep 500
  ${EndIf}
  IfFileExists "$INSTDIR\NomeBanido.exe" 0 +3
    ExecWait '"$INSTDIR\NomeBanido.exe" --quit'
    Sleep 800
!macroend

Section
  ${GetParameters} $Pede
  StrCpy $Solto ""
  ClearErrors
  ${GetOptions} $Pede "/PORTATIL" $0
  ${IfNot} ${Errors}
    StrCpy $Solto 1
  ${EndIf}
  !insertmacro FECHA
  ClearErrors
  ${GetOptions} $Pede "/ESPERA=" $1
  ${IfNot} ${Errors}
    System::Call 'kernel32::OpenProcess(i 0x100000, i 0, i r1) p .r9'
    ${If} $9 P<> 0
      System::Call 'kernel32::WaitForSingleObject(p r9, i 30000)'
      System::Call 'kernel32::CloseHandle(p r9)'
    ${EndIf}
  ${EndIf}
  SetOutPath "$INSTDIR"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\app.velha"
  RMDir /r "$INSTDIR\app.nova"
  Delete "$INSTDIR\app.prova"
  Delete "$INSTDIR\app.troca"
  Delete "$INSTDIR\app.caiu"
  File /r "${PASTA}\*.*"
  ${If} $Solto <> 1
    Call Registra
  ${EndIf}
  ClearErrors
  ${GetOptions} $Pede "/VOLTA=" $Volta
  ${IfNot} ${Errors}
    Exec '"$INSTDIR\NomeBanido.exe" --janela $Volta'
  ${EndIf}
SectionEnd

Function Registra
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  CreateShortcut "$SMPROGRAMS\Nome Banido.lnk" "$INSTDIR\NomeBanido.exe"
  CreateShortcut "$DESKTOP\Nome Banido.lnk" "$INSTDIR\NomeBanido.exe"
  WriteRegStr HKCU "Software\Nome Banido" "Pasta" "$INSTDIR"
  ClearErrors
  ReadRegDWORD $ComLoL HKCU "Software\Nome Banido" "ComLoL"
  ${If} ${Errors}                                     ; primeira vez: vem marcado na última tela, e quem instala decide
    StrCpy $ComLoL 1
  ${ElseIf} ${Silent}
  ${AndIf} $ComLoL <> 0
    !insertmacro LIGA
  ${EndIf}
  WriteRegStr HKCU "${CHAVE}" "DisplayName" "Nome Banido"
  WriteRegStr HKCU "${CHAVE}" "DisplayVersion" "${VERSAO}"
  WriteRegStr HKCU "${CHAVE}" "DisplayIcon" "$INSTDIR\NomeBanido.exe"
  WriteRegStr HKCU "${CHAVE}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "${CHAVE}" "QuietUninstallString" '"$INSTDIR\Desinstalar.exe" /S'
  WriteRegStr HKCU "${CHAVE}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "${CHAVE}" "NoModify" 1
  WriteRegDWORD HKCU "${CHAVE}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${CHAVE}" "EstimatedSize" "$0"
FunctionEnd

Section "Uninstall"
  !insertmacro FECHA
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\app.velha"
  RMDir /r "$INSTDIR\app.nova"
  RMDir /r "$INSTDIR\app.parte"
  RMDir /r "$INSTDIR\app.ruim"
  Delete "$INSTDIR\app.prova"
  Delete "$INSTDIR\app.troca"
  Delete "$INSTDIR\app.caiu"
  Delete "$INSTDIR\NomeBanido.exe"
  Delete "$INSTDIR\LEIA-ME.txt"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Nome Banido.lnk"
  Delete "$DESKTOP\Nome Banido.lnk"
  DeleteRegValue HKCU "${COMECA}" "Nome Banido"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run" "Nome Banido"
  DeleteRegKey HKCU "${CHAVE}"
  DeleteRegKey HKCU "Software\Nome Banido"
  MessageBox MB_OK|MB_ICONINFORMATION "Desinstalado. O seu histórico continua guardado em $LOCALAPPDATA\Fita, caso você volte. Se não quiser mais nada, pode apagar essa pasta." /SD IDOK
SectionEnd
