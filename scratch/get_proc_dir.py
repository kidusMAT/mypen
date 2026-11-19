import ctypes
from ctypes import wintypes
import subprocess

# Let's get open files or working directory using PowerShell handle or netstat
ps_cmd = """
$proc = Get-Process -Id 14008
$proc.MainModule.FileName
$proc.Path
"""
res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
print(res.stdout)
