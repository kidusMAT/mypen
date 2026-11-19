import subprocess, json

cmd = "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -in (11696, 14008, 21796) } | Select-Object ProcessId, CommandLine | ConvertTo-Json"
res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
print(res.stdout)
