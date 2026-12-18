# Refresh every morning

Scheduling is optional. First put the extracted folder somewhere permanent that only you can edit, complete setup in [START.md](START.md) and run a manual refresh. Check the board and any source warnings.

If you used **Preview daily schedule → Enable daily refresh** in the wizard, skip installation here. Check status and the first actual run instead. Saving a preference alone never registers or removes a timer. When changing a schedule, remove the old one deliberately.

Use the **optional** folder as your regular user. From the extracted project folder, run `cd optional` once. On Windows, replace `python3` with `py -3`. Preview the time, folder and Python interpreter without installing anything.

```
python3 schedule_board.py preview --at 08:00
```

If you want a daily refresh, choose a local time in 24-hour format and run both commands below. The default is 08:00.

```
python3 schedule_board.py install --at 08:00
python3 schedule_board.py status
```

This registers `board.py refresh` with your Mac’s LaunchAgents, Windows Task Scheduler via Windows PowerShell, or a Linux systemd user timer. It uses your local settings and contacts your configured sources. It does not open a browser, run a coding agent, send messages or apply for work.

**Check the first run.** Stay signed in, awake and online at the chosen time. Reload the board afterward and check the refresh time and source warnings. Scheduler status alone cannot confirm a successful download. A sleeping or disconnected computer may refresh late or miss a run. Run `python3 board.py refresh` to catch up.

## Stop, move or troubleshoot

Before moving the folder, changing Python or changing the time, run the following in the original folder. Your board and saved decisions stay in place.

```
python3 schedule_board.py remove
```

Run preview and install again when ready. Each folder gets its own schedule name. If you already moved it, put it back at the old location to remove its schedule first.

If setup fails, check `status` and the printed schedule name. Remove any partial installation before retrying. On macOS, check background item and folder permissions. On Windows, check the task in Task Scheduler. On Linux, check that your session supports `systemctl --user`. If your device blocks scheduling, keep using manual refreshes. No administrator access or password is needed by this helper.
