Option Explicit

Dim fso, shell, env, root, venv, pyw, hudDir, electronExe
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

' Portable launcher: this script's folder is the Jarvis root.
root = fso.GetParentFolderName(WScript.ScriptFullName) & "\"
Set env = shell.Environment("PROCESS")
env("JARVIS_HOME") = root
shell.CurrentDirectory = root

venv = root & ".venv"
If Not fso.FolderExists(venv) Then venv = root & "venv"
pyw = venv & "\Scripts\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = "pythonw"

' Start Ollama brain in background (if installed) so Jarvis has a local mind.
On Error Resume Next
shell.Run Q("ollama") & " serve", 0, False
On Error GoTo 0
WScript.Sleep 2000

shell.Run Q(pyw) & " " & Q(root & "core\server.py"), 0, False
shell.Run Q(pyw) & " " & Q(root & "services\spotify\spotify_daemon.py"), 0, False

hudDir = root & "hud_app"
shell.CurrentDirectory = hudDir
electronExe = hudDir & "\node_modules\electron\dist\electron.exe"
If fso.FileExists(electronExe) Then
    shell.Run Q(electronExe) & " " & Q(hudDir), 0, False
Else
    shell.Run "cmd /c cd /d " & Q(hudDir) & " && npm start", 0, False
End If

Function Q(value)
    Q = """" & value & """"
End Function
