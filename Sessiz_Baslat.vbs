Set WshShell = CreateObject("WScript.Shell")
' Botu tamamen sessiz modda baslatir (0 parametresi pencereyi gizler)
WshShell.Run "venv\Scripts\pythonw.exe main.py", 0
Set WshShell = Nothing
