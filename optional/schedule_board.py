"""Optional daily refresh for this copy of Next up, using the local user scheduler."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys


def clock(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise argparse.ArgumentTypeError("Use local 24-hour time, e.g. 08:00.")
    return value


def run(args, env=None, check=True):
    result = subprocess.run(args, env=env, capture_output=True, timeout=45,
                            stdin=subprocess.DEVNULL, text=True, errors="replace")
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or f"{args[0]} returned {result.returncode}")
    return result


def unit_arg(value):
    # systemd uses its own quoting rules. The ':' prefix disables $ expansion.
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def units(folder, name, command, at):
    service = f"""[Unit]
Description=Next up daily refresh
[Service]
Type=oneshot
WorkingDirectory={str(folder).replace('%', '%%')}
ExecStart=:{' '.join(map(unit_arg, command))}
"""
    timer = f"""[Unit]
Description=Next up daily refresh
[Timer]
OnCalendar=*-*-* {at}:00
Persistent=true
[Install]
WantedBy=timers.target
"""
    return {name + ".service": service.encode(), name + ".timer": timer.encode()}


def agent(folder, name, command, at):
    hour, minute = map(int, at.split(":"))
    return {name + ".plist": plistlib.dumps({
        "Label": name, "ProgramArguments": command, "WorkingDirectory": str(folder),
        "StartCalendarInterval": {"Hour": hour, "Minute": minute}
    })}


# Only fixed code is passed to PowerShell. Paths and arguments are separate data.
WINDOWS = {
    "install": r"""
$action = New-ScheduledTaskAction -Execute $env:NUP_PY -Argument $env:NUP_ARGS -WorkingDirectory $env:NUP_DIR
$when = [DateTime]::Today.AddHours([int]$env:NUP_H).AddMinutes([int]$env:NUP_M)
$trigger = New-ScheduledTaskTrigger -Daily -At $when
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -RunLevel Limited -TaskName $env:NUP_NAME -TaskPath '\' | Out-Null
""",
    "status": r"""
$t = Get-ScheduledTask -TaskName $env:NUP_NAME -TaskPath '\'
$i = Get-ScheduledTaskInfo -InputObject $t
Write-Output "State $($t.State)   Next $($i.NextRunTime)   Last result $($i.LastTaskResult)"
if ($t.State -notin @('Ready','Running')) { exit 1 }
""",
    "remove": r"""
Unregister-ScheduledTask -TaskName $env:NUP_NAME -TaskPath '\' -Confirm:$false
"""
}


def windows(action, folder, name, command, at):
    env = dict(os.environ, NUP_NAME=name, NUP_DIR=str(folder), NUP_PY=command[0],
               NUP_ARGS=subprocess.list2cmdline(command[1:]), NUP_H=at[:2], NUP_M=at[3:])
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = run([str(powershell), "-NoProfile", "-NonInteractive", "-Command",
                  "$ErrorActionPreference='Stop'\n" + WINDOWS[action]], env=env)
    if result.stdout.strip():
        print(result.stdout.strip())


def create_files(files):
    created = []
    try:
        for path, data in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                created.append(path)
                handle.write(data)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def schedule(action, at, folder, home, platform, python):
    if action not in ("preview", "install", "status", "remove"):
        raise ValueError("Unknown schedule action.")
    command = [python, "-B", str(folder / "board.py"), "refresh"]
    identity = os.path.normcase(str(folder)) + "\0" + os.path.normcase(str(home))
    name = "local.next-up." + hashlib.sha256(os.fsencode(identity)).hexdigest()[:16]
    print("Schedule", name)
    if platform not in ("darwin", "linux", "win32"):
        raise RuntimeError("Unsupported scheduler. Run board.py refresh manually.")
    if action in ("preview", "install"):
        print("Daily at", at, "local time in", folder)
        print("Program and arguments", json.dumps(command, ensure_ascii=False))
        if any(re.search(r"[\x00-\x1f]", value) or value != value.rstrip() for value in command):
            raise RuntimeError("Use paths without control characters or trailing whitespace.")
        if platform == "win32" and any("%" in part for part in command):
            raise RuntimeError("Use a folder and Python path without % for Task Scheduler.")
        if action == "preview":
            print("Preview only. Run schedule_board.py install --at", at, "to enable it.")
            return
        if not (folder / "board.py").is_file():
            raise RuntimeError("Missing board.py. Extract the complete kit first.")

    if platform == "win32":
        windows(action, folder, name, command, at)
        if action == "install":
            windows("status", folder, name, command, at)
        return

    if action in ("install", "remove") and os.geteuid() == 0:
        raise RuntimeError("Use a normal desktop session without sudo.")
    mac = platform == "darwin"
    if mac:
        directory = home / "Library/LaunchAgents"
        config = agent(folder, name, command, at)
        domain = f"gui/{os.getuid()}"
        job = domain + "/" + name
        ctl = ["/bin/launchctl"]
        status = ctl + ["print", job]
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
        directory = (base if base.is_absolute() else home / ".config") / "systemd/user"
        config = units(folder, name, command, at)
        job = name + ".timer"
        ctl = ["systemctl", "--user"]
        status = ctl + ["show", job, "--property=LoadState,ActiveState,UnitFileState,NextElapseUSecRealtime"]

    files = {directory / key: data for key, data in config.items()}
    first = next(iter(files))
    if action == "status":
        result = run(status)
        if mac:
            print("Loaded in launchd.")
            for line in result.stdout.splitlines():
                if line.strip().startswith(("last exit code =", "runs =")):
                    print(line.strip())
            if first.is_file():
                rule = plistlib.loads(first.read_bytes())["StartCalendarInterval"]
                print(f"Configured for {rule['Hour']:02}:{rule['Minute']:02} local time.")
        else:
            print(result.stdout.strip())
            states = result.stdout.splitlines()
            if "ActiveState=active" not in states or "UnitFileState=enabled" not in states:
                raise RuntimeError("The user timer is missing, inactive or disabled.")
        if not all(path.is_file() for path in files):
            raise RuntimeError("Schedule files missing. Check the scheduler before reinstalling.")
    elif action == "install":
        create_files(files)
        try:
            if mac:
                run(ctl + ["bootstrap", domain, str(first)])
            else:
                run(ctl + ["daemon-reload"])
                run(ctl + ["enable", "--now", job])
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            print("Setup incomplete. Files saved in", directory, "— check status and remove before retrying.")
            raise
        schedule("status", at, folder, home, platform, python)
    else:
        present = [path for path in files if path.exists()]
        if not present:
            raise RuntimeError("No schedule files here. Check the name in your scheduler.")
        for path in present:
            data = path.read_bytes()
            if mac:
                owned = plistlib.loads(data).get("Label") == name
            else:
                owned = data.startswith(b"[Unit]\nDescription=Next up daily refresh\n")
            if not owned or path.is_symlink():
                raise RuntimeError(f"Unexpected schedule file. Inspect {path} before removing.")
        if mac:
            loaded = run(status, check=False)
            if loaded.returncode == 0:
                run(ctl + ["bootout", job])
            elif "Could not find service" not in loaded.stderr:
                raise RuntimeError(loaded.stderr or "Unable to check launchd.")
        elif (directory / job).exists():
            run(ctl + ["disable", "--now", job])
        for path in present:
            path.unlink()
        if not mac:
            run(ctl + ["daemon-reload"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "install", "status", "remove"))
    parser.add_argument("--at", type=clock, default="08:00", help="Local HH:MM for preview or install")
    args = parser.parse_args()
    try:
        schedule(args.action, args.at, Path(__file__).resolve().parent, Path.home(),
                 sys.platform, os.path.abspath(sys.executable))
    except (OSError, RuntimeError, KeyError, ValueError, plistlib.InvalidFileException,
            subprocess.TimeoutExpired) as exc:
        print("Could not confirm", args.action, "—", exc, file=sys.stderr)
        print("See SCHEDULE.md. You can still run board.py refresh manually.", file=sys.stderr)
        return 1
    if args.action == "remove":
        print("Removed this schedule. Board files are unchanged.")
    elif args.action in ("status", "install"):
        print("Check the board timestamp and source warnings after the next run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
