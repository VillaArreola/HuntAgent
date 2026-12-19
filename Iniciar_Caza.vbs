Option Explicit

Dim shell, files, baseDir, pythonw, launcher
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")

baseDir = files.GetParentFolderName(WScript.ScriptFullName)
pythonw = baseDir & "\.venv\Scripts\pythonw.exe"
launcher = baseDir & "\Iniciar_Caza.pyw"

If Not files.FileExists(pythonw) Then
    MsgBox "No se encontro .venv\Scripts\pythonw.exe", vbCritical, "Hunt Agent"
    WScript.Quit 2
End If

shell.CurrentDirectory = baseDir
shell.Run Chr(34) & pythonw & Chr(34) & " " & Chr(34) & launcher & Chr(34), 0, False
