# GMS Signage

One Pi 5 per TV. Python runs a full-screen WebKitGTK view inside a minimal Sway session on Raspberry Pi OS Lite (64-bit, Bookworm or Trixie). No desktop, separate browser configuration, pip, Google keys or production web server. Use the system Python and run as a normal user. Commands assume you're in the extracted gms-signage directory.

## Try it on Windows 11 first

Use WSL2 with Ubuntu 24.04 or Debian 13 and WSLg. From a WSL terminal in the extracted folder run

```sh
bash install.sh wsl
bash demo.sh
```

A local clock and a square image should alternate every three seconds. Escape closes the window. Try `bash demo.sh --rotation left` for an upright portrait preview or add `--no-screenshots` to disable image caching. The demo alone starts a loopback server on port 8787. To test fallback, wait for both Saved messages, close the demo and run the following with the same orientation. Leave the demo server stopped.

```sh
/usr/bin/python3 player.py --windowed --csv demo.csv
```

If the window doesn't open, check that WSLg is enabled and DISPLAY or WAYLAND_DISPLAY is set. For graphics problems try `WEBKIT_DISABLE_DMABUF_RENDERER=1 bash demo.sh`.

## One Google spreadsheet per store

1. Set General access to Anyone with the link, Viewer. Keep editor access restricted. Every tab must be safe for public viewing. Anyone who can edit can control the TV.
2. Create one tab per TV. Copy the header from template.csv, or import that CSV and replace the sample URLs. Use literal public web or direct image URLs.
3. Format Start, End and Days as **Plain text** before entering values. Google's query endpoint can drop mixed date and time values in auto-formatted columns. Use 24-hour times. Enabled can be a checkbox.
4. Edit the .env created by install.sh in this directory. Paste the ordinary Google Sheets URL or ID and the exact tab name. The tab name controls selection even if the link includes a gid.

```ini
GMS_SHEET=https://docs.google.com/spreadsheets/d/REPLACE_ME/edit
GMS_TAB="Front Counter"
GMS_ROTATION=normal
GMS_RESOLUTION=auto
GMS_SCREENSHOTS=true
GMS_REFRESH=60
GMS_TIMEZONE=America/New_York
```

Preview the selected sheet in WSL. The first command lists currently eligible slides and reports download errors.

```sh
/usr/bin/python3 player.py --check
/usr/bin/python3 player.py --windowed
```

## Install on the Pi

Copy the directory, including your .env, to the Pi user's home directory. Connect the TV before boot. From the folder on the Pi run

```sh
bash install.sh pi
/usr/bin/python3 player.py --check
bash autostart.sh
sudo raspi-config
```

In raspi-config select console boot and enable console auto-login for the player user. Menu names vary by OS release. Reboot. Use a dedicated account because anyone at the console has access to that login. The startup script appends a marked block to your Bash login profile, only for tty1. SSH remains available. Keep the install directory in place.

For a manual test before enabling startup, run `bash pi.sh` at the Pi's local text console. With auto, the TV uses its preferred HDMI mode at scale 1. Set rotation to **left** if you physically turned the TV counterclockwise. This rotates the output clockwise to compensate. Use **right** for the opposite mount. The session hides the pointer, disables console blanking and launches no idle manager. Check the TV's own power-saving settings too.

- Ctrl+Alt+Q exits to the console. If the player process quits, the launcher retries in three seconds.
- Inspect logs over SSH with `journalctl -t gms-signage -f`. To check output mode in Sway use `SWAYSOCK=$(ls /run/user/$(id -u)/sway-ipc.*.sock | head -1) swaymsg -t get_outputs` as the player user.
- After changing .env, reboot. Sheet edits are picked up automatically.
- To suspend auto-start, run `touch ~/.stop-gms-signage` and reboot. Remove that file to resume. To uninstall the login hook, run `bash autostart.sh remove` and disable console auto-login in raspi-config.

## Schedule rules

| Column | Meaning |
|---|---|
| URL | Required HTTP or HTTPS link. Blank rows are skipped. |
| Seconds | Positive whole seconds, default 15. |
| Start | Inclusive lower bound. Blank means no lower bound. |
| End | Exclusive time or timestamp. A date alone includes that entire day. Blank means no upper bound. |
| Days | Full or three-letter English weekday names separated by commas or spaces. Blank means every day. |
| Enabled | Blank or TRUE plays. FALSE skips. |

All populated conditions must match. Dates use 2027-01-31, daily times use 13:00, timestamps use 2027-01-31 13:00. Every Pi uses Eastern time by default including DST. Make sure the Pi's clock is correct, especially after losing power offline.

- Fri with 22:00 to 02:00 includes the first two hours of Saturday.
- Start 2027-05-01 and End 14:00 plays before 2 pm every day from May 1 onward. A date or timestamp is a fixed boundary, a time alone repeats daily.
- Equal daily times, reversed dates, unrecognized weekdays and invalid durations skip the row. Leave times blank for all day. For distinct windows use separate rows.
- Row order repeats. Changes to the list restart at the first eligible row. Slides load up to two seconds ahead and cut directly when ready. Slow pages can extend the previous slide. An expired slide is removed even if the next page is still loading.
- With nothing playable the screen reads **No Slides Configured Yet**.

## Resolution

Set GMS_RESOLUTION=1920x1080 or GMS_RESOLUTION=3840x2160 in .env. Enter the physical landscape mode even for portrait. Left and right rotation swap the dimensions automatically. Restart the player after edits. The default auto keeps the TV preferred mode and a small WSL preview (960x540 or 450x800). An explicit size requests that window size in WSL and that HDMI mode on the Pi. Windows may constrain oversized windows. Use a supported TV mode. If Sway rejects it, the player logs a warning and continues. Override for one run with `/usr/bin/python3 player.py --windowed --resolution 1280x720`. Explicit sizes get their own screenshot folders and can fall back to older sizes offline.

## Configuration and offline mode

Command line overrides environment, then the selected config file, then defaults. Config files use simple KEY=value lines with optional quotes and whole-line # comments. Use --config path or GMS_CONFIG to select a different file. All names below also work as GMS_ environment keys in uppercase. Use --help for details.

```sh
bash pi.sh --sheet 'YOUR_ID' --tab 'TV 2' --rotation left --no-screenshots
/usr/bin/python3 player.py --config counter.env --windowed --screenshots
GMS_SCREENSHOTS=false /usr/bin/python3 player.py --windowed --csv demo.csv
```

Other options include --cache, --refresh, --timezone and --no-windowed. Use --csv for a local file instead of Sheets. Run `/usr/bin/python3 -m unittest` for the standard-library tests.

The last readable playlist is stored under ~/.cache/gms-signage, separately per sheet and tab. A failed download or missing URL header preserves it. An intentionally empty sheet with headers clears it. A bad individual row is skipped. Preview and TV images use separate directories by orientation.

With screenshots enabled, snapshots.py saves one PNG per URL on first display and refreshes it on the first successful display at least 30 minutes later. It captures only active slides, after up to two seconds of render time. An outage, HTTP error or 12-second load timeout uses the saved image. Failed URLs retry after about a minute. A slide never seen successfully has no offline copy. Screenshots off disables both PNG capture and playback. The playlist still caches.

A cached clock is frozen. Pages that return HTTP 200 with a login prompt, error message or slow JavaScript may still be captured. Verify the actual menu pages and test unplugging the network before putting this into service.
 
## Automatic cleanup

With screenshots enabled, the player checks the current sheet and tab on the first successful refresh, whenever the CSV changes, and daily. When a URL disappears, the player records its hash and the time in removed.json. After 30 days, a successful refresh confirming the URL is still absent allows deletion of its PNGs across preview, TV, rotations and sizes. Reintroducing the URL cancels the countdown. Even disabled or out-of-season rows count as listed. A failed refresh never triggers deletion. The playlist, other tabs and files outside the screenshot naming scheme are left alone. The player recreates missing folders on the next successful write. No cron job or system configuration is needed.
