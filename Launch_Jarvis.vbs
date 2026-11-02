Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Jarvis"
WshShell.Run "C:\Jarvis\venv\Scripts\pythonw.exe C:\Jarvis\core\server.py", 0, False
WshShell.Run "C:\Jarvis\venv\Scripts\pythonw.exe C:\Jarvis\services\spotify\spotify_daemon.py", 0, False
WshShell.CurrentDirectory = "C:\Jarvis\hud_app"
If CreateObject("Scripting.FileSystemObject").FileExists("C:\Jarvis\hud_app\node_modules\electron\dist\electron.exe") Then
    WshShell.Run """C:\Jarvis\hud_app\node_modules\electron\dist\electron.exe"" ""C:\Jarvis\hud_app""", 0, False
Else
    WshShell.Run "cmd /c npm start", 0, False
End If
