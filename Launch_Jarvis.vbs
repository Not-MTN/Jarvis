Option Explicit

Dim fso, shell, root
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = root
' Use the same dependency checks, service order and post-launch report as the batch launcher.
shell.Run "cmd.exe /d /c Start_Jarvis.bat", 0, False
