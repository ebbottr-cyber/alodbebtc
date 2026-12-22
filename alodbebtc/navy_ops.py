"""Read-only operating system and Task Scheduler observations."""

import os
import platform
import shutil
import subprocess
import sys
from collections import deque
from time import time

# This command is fixed at startup. No request input or task argument is interpolated.
TASK_INVENTORY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$rows = @(Get-ScheduledTask | Where-Object {
  $_.TaskName -match '^ALODBEBTC($|-)|(^|[-_])(FREQAI|KAISER|BIST|NASDAQ)([-_]|$)'
} | Select-Object -First 100 | ForEach-Object {
  $task = $_
  $info = Get-ScheduledTaskInfo -InputObject $task -ErrorAction SilentlyContinue
  [pscustomobject]@{ name=$task.TaskName; path=$task.TaskPath; state=[string]$task.State;
    last_run=if ($info.LastRunTime.Year -gt 2000) { $info.LastRunTime.ToUniversalTime().ToString('o') };
    next_run=if ($info.NextRunTime.Year -gt 2000) { $info.NextRunTime.ToUniversalTime().ToString('o') };
    last_result=if ($info.LastRunTime.Year -gt 2000) { $info.LastTaskResult } }
})
ConvertTo-Json -InputObject $rows -Compress
"""


class Operations:
    def __init__(self, config, state=None, enabled=True):
        self.config = config
        self.state = state
        self.enabled = enabled
        self.history = deque(maxlen=120)
        self.previous_cpu = None

    def resources(self):
        if not self.enabled:
            return {}
        import psutil

        memory = psutil.virtual_memory()
        disk = shutil.disk_usage(self.state or os.getcwd())
        sample = {"at": int(time()), "value": memory.percent}
        self.history.append(sample)
        cpu = psutil.cpu_times()
        current = (sum(getattr(cpu, key, 0) for key in ("user", "system", "idle", "nice", "iowait",
                    "irq", "softirq", "steal", "interrupt", "dpc")), cpu.idle + getattr(cpu, "iowait", 0))
        percent = None
        if self.previous_cpu is not None:
            total, idle = (later - earlier for later, earlier in zip(current, self.previous_cpu))
            if total > 0 and 0 <= idle <= total:
                percent = round(100 * (1 - idle / total), 1)
        self.previous_cpu = current
        return {"system": platform.system(), "python": platform.python_version(), "cpu_percent": percent,
                "logical_cpus": psutil.cpu_count(), "ram_percent": memory.percent, "ram_total": memory.total,
                "ram_available": memory.available, "ram_used": memory.total - memory.available,
                "disk_total": disk.total, "disk_free": disk.free, "observed_at": sample["at"],
                "ram_history": list(self.history)}

    def services(self):
        if sys.platform != "win32" or not self.enabled:
            return []
        import json

        executable = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                  r"System32\WindowsPowerShell\v1.0\powershell.exe")
        result = subprocess.run([executable, "-NoProfile", "-NonInteractive", "-Command", TASK_INVENTORY],
                                stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=6)
        if len(result.stdout) > 131072:
            raise ValueError("Task inventory too large")
        return json.loads(result.stdout.decode("utf-8-sig"))

    def shared_lock(self, now):
        from pathlib import Path

        path = self.config.get("shared_lock")
        if not path or not self.enabled:
            return {"status": "UNAVAILABLE"}
        try:
            observed = Path(path).stat().st_mtime
        except FileNotFoundError:
            return {"status": "UNAVAILABLE"}
        return {"status": "PRESENT", "modified_at": observed,
                "age_seconds": max(0, now - observed)}
