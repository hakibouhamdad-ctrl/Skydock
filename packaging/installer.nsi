; Installeur Skydock (NSIS 3). Appel :  makensis /DAPP_VERSION=0.1.0 packaging\installer.nsi
; Prérequis : dist\Skydock\ généré par PyInstaller. Aucun modèle Ollama n'est inclus.
!ifndef APP_VERSION
  !define APP_VERSION "0.1.0"
!endif
!define APP_NAME "Skydock"
!define APP_EXE  "Skydock.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Skydock"
!define RUN_KEY    "Software\Microsoft\Windows\CurrentVersion\Run"

Unicode True
SetCompressor /SOLID lzma
RequestExecutionLevel user
Name "${APP_NAME}"
OutFile "..\dist\Skydock Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Skydock"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"

!include "MUI2.nsh"
!define MUI_ICON "..\assets\skydock.ico"
!define MUI_UNICON "..\assets\skydock.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Lancer Skydock maintenant"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Lancer Skydock au démarrage de Windows"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION RegisterAutostart
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Function RegisterAutostart
  WriteRegStr HKCU "${RUN_KEY}" "Skydock" '"$INSTDIR\${APP_EXE}" --background'
FunctionEnd

Section "Install"
  ; Ferme proprement une instance en cours pour pouvoir remplacer les fichiers
  nsExec::Exec 'taskkill /F /IM "${APP_EXE}"'
  SetOutPath "$INSTDIR"
  File /r "..\dist\Skydock\*.*"
  SetOutPath "$INSTDIR\_internal\assets"
  File "..\dist\Skydock\_internal\assets\logo.png"
  File "..\dist\Skydock\_internal\assets\logo_white.png"
  File "..\dist\Skydock\_internal\assets\skydock.png"
  File "..\dist\Skydock\_internal\assets\skydock.ico"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\Skydock"
  CreateShortcut "$SMPROGRAMS\Skydock\Skydock.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortcut "$SMPROGRAMS\Skydock\Désinstaller Skydock.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\Skydock.lnk" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM "${APP_EXE}"'
  DeleteRegValue HKCU "${RUN_KEY}" "Skydock"
  DeleteRegKey HKCU "${UNINST_KEY}"
  Delete "$DESKTOP\Skydock.lnk"
  RMDir /r "$SMPROGRAMS\Skydock"
  RMDir /r "$INSTDIR"
  ; Les données utilisateur (%APPDATA%\Skydock) sont conservées volontairement.
SectionEnd
