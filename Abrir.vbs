' Abre Magicsend sin ventana y muestra el codigo para el iPhone.
' Con /silencio al final, no muestra el codigo.
Set sh = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
servidor = fs.GetParentFolderName(WScript.ScriptFullName) & "\app\servidor.py"
py = BuscarPython()
If py = "" Then
  MsgBox "Falta Python. Instalalo desde python.org y vuelve a abrir Magicsend.", 48, "Magicsend"
  WScript.Quit
End If
sh.Run """" & py & """ """ & servidor & """", 0, False
If WScript.Arguments.Count = 0 Then
  WScript.Sleep 1500
  sh.Run "http://localhost:8765/"
End If

Function BuscarPython()
  BuscarPython = ""
  datos = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%")
  programas = sh.ExpandEnvironmentStrings("%ProgramFiles%")
  For Each base In Array(datos & "\Python", datos & "\Programs\Python", programas)
    If fs.FolderExists(base) Then
      For Each c In fs.GetFolder(base).SubFolders
        n = LCase(c.Name)
        If Left(n, 12) = "pythoncore-3" Or Left(n, 7) = "python3" Then
          If fs.FileExists(c.Path & "\python.exe") Then BuscarPython = c.Path & "\python.exe"
        End If
      Next
    End If
    If BuscarPython <> "" Then Exit Function
  Next
End Function
