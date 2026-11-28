Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Downloader\bot"
WshShell.Run "cmd /c run_bot.bat", 0, False
