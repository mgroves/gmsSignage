# GMS Signage

[![Tests](https://github.com/mgroves/gmsSignage/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/mgroves/gmsSignage/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/mgroves/gmsSignage?label=release)](https://github.com/mgroves/gmsSignage/releases/latest)
[![Python 3.11 to 3.13](https://img.shields.io/badge/Python-3.11%E2%80%933.13-3776AB?logo=python&logoColor=white)](#running-tests)
[![Raspberry Pi 5](https://img.shields.io/badge/Raspberry%20Pi-5-A22846?logo=raspberrypi&logoColor=white)](#install-on-a-raspberry-pi)
[![Custom license](https://img.shields.io/badge/license-custom-555555)](LICENSE)

Turn a Raspberry Pi 5 and an HDMI TV into a digital sign. Put web pages and image URLs in a Google Sheet, choose when each slide should appear, and let the Pi play them in order. Edit the sheet from anywhere to change what's on screen.

Use one Pi per TV and one spreadsheet per store, with a separate tab for each TV. The player supports JavaScript, portrait and landscape displays, and offline playback from saved screenshots.

[Install on a Pi](#install-on-a-raspberry-pi) · [Set up Google Sheets](#set-up-google-sheets) · [Try it on Windows](#try-it-on-windows-with-wsl) · [Troubleshooting](#troubleshooting) · [Publish a release](#publish-a-release)

## Install on a Raspberry Pi

### Example setup for one 1080p TV

This setup uses a **Raspberry Pi 5 with 2 GB of RAM** running Raspberry Pi OS Lite (64-bit, Trixie). You can do the entire installation from another computer over SSH. No keyboard or mouse is needed at the TV.

- Raspberry Pi 5 and a suitable USB-C power supply, such as the Raspberry Pi 27W supply
- microSD card (32 GB, for example) and a card reader for your computer
- Micro HDMI to HDMI cable and a TV or monitor that supports 1920×1080
- Wi-Fi or Ethernet with internet access for installation and first playback

### Prepare the microSD card

If your Pi already runs Raspberry Pi OS Lite (64-bit, Bookworm or Trixie) and you can log in, [skip to the download](#1-download-and-verify-the-release).

1. Open [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on your computer. Choose **Raspberry Pi 5**, **Raspberry Pi OS Lite (64-bit)** and your microSD card.
2. In **Customisation**, set a hostname such as `gms-display-a`, create a user such as `signage`, and set a password and time zone. Enter your Wi-Fi details if you're using Wi-Fi.
3. Enable **SSH** under remote access. Choose password authentication to use the password you just set, or configure your SSH public key.
4. Double-check the selected card before clicking **Write**. Imager erases the card and formats it for you. Wait for verification to finish.
5. Insert the card into the powered-off Pi. Connect the TV to either micro HDMI port, connect Ethernet if needed, then plug in power.

### Connect from your computer

Allow a couple of minutes for the first boot. From PowerShell or a terminal on the same network, use the username and hostname you chose in Imager.

```bash
ssh signage@gms-display-a.local
```

If the hostname doesn't resolve, use the Pi's IP address from your router in place of `gms-display-a.local`. Once connected, run the installation commands below in that SSH session as the display user.

### 1. Download and verify the release

Find the version you want on [GitHub Releases](https://github.com/mgroves/gmsSignage/releases/latest). Use the **gms-signage-vX.Y.Z.tar.gz** asset and its matching **.sha256** file. The example below downloads both. Change only `VERSION` for a different release.

```bash
cd "$HOME"
VERSION=v0.0.6
PACKAGE="gms-signage-${VERSION}"
BASE="https://github.com/mgroves/gmsSignage/releases/download/${VERSION}"

wget -q -O "$PACKAGE.tar.gz" "$BASE/$PACKAGE.tar.gz" &&
wget -q -O "$PACKAGE.tar.gz.sha256" "$BASE/$PACKAGE.tar.gz.sha256" &&
sha256sum -c "$PACKAGE.tar.gz.sha256" &&
tar -xzf "$PACKAGE.tar.gz" &&
cd "$PACKAGE"
```

Look for `OK` next to the archive name. If the download or checksum fails, stop and check the version and filenames. Run the remaining commands from the extracted directory.

### 2. Install dependencies and configure the TV

```bash
bash install.sh pi
nano .env
```

The installer uses `sudo` to install system Python, WebKitGTK and Sway. You don’t need a desktop, a separate browser, pip or Google API keys.

The installer creates `.env` from `.env.example` if it doesn't already exist. [Set up your spreadsheet](#set-up-google-sheets), then enter its URL or ID and the exact tab name for this TV.

```ini
GMS_SHEET=https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID/edit
GMS_TAB="DisplayA"
GMS_ROTATION=normal
GMS_RESOLUTION=1920x1080
GMS_SCREENSHOTS=true
GMS_REFRESH=60
GMS_TIMEZONE=America/New_York
```

In nano, press **Ctrl+O**, **Enter**, then **Ctrl+X**. For a second TV in the same store, use the same sheet URL and change `GMS_TAB`.

### 3. Check the playlist

```bash
/usr/bin/python3 player.py --check
```

This downloads the playlist and prints the duration and URL of each slide eligible **right now**. It doesn't open a window or test the individual pages. If the list is empty, check the tab name, schedule, time zone and Enabled column.

**Using SSH?** Continue to step 4. The Pi will start full-screen playback on the TV after reboot.

If you have a keyboard attached, you can optionally test playback from the Pi's local text console before enabling startup.

```bash
bash pi.sh
```

Let the display complete a full loop. Check the orientation and image sizing, then press **Ctrl+Alt+Q** to return to the console.

### 4. Start automatically on boot

```bash
bash update.sh --init .
sudo raspi-config
```

Choose console boot and enable console auto-login for the display user. Menu names vary by OS release. Use a dedicated account because anyone with physical access to the console can use that login.

```bash
sudo reboot
```

The startup script adds a block to the user's Bash login profile for `tty1` only. SSH sessions remain available. The initializer copies the installed release into `~/gms-signage/releases/` and makes `~/gms-signage/current` point to it. Keep `~/gms-signage` in place. **Edit `~/gms-signage/.env` from now on.** The original download folder is separate. See [updating a Pi](#updating-a-pi) for subsequent releases.

### 5. Verify playback

After reboot, the TV should cycle through the eligible slides. Reconnect from your computer using the same SSH command, then run these checks on the Pi.

```bash
journalctl -b -t gms-signage -n 30 --no-pager
swaymsg -s /run/user/$(id -u)/sway-ipc.*.sock -t get_outputs
```

Look for `Showing slide` in the logs and `1920x1080` under **Current mode**. With screenshots enabled, a `Saved` entry means the player wrote an offline copy. Let the TV complete one loop to check every slide.

### HDMI recovery

The Pi checks both micro HDMI ports every two seconds. If it boots without a display, the launcher waits and logs `Waiting for an HDMI display.` Connect one TV to either port to start playback.

When the Pi detects a disconnection or a port change, it closes the graphical session. Once it detects a display again, it starts a new session and reapplies resolution and rotation. The playlist starts at the first eligible slide. A TV that keeps its HDMI connection active in standby can leave the player running the whole time.

Press **Ctrl+Alt+Q** to deliberately return to the console. Reconnecting a cable after that won't restart playback. Reboot to resume automatic startup.

## Raspberry Pi 5 test results

The overnight test used a 2 GB Pi 5, Raspberry Pi OS Lite (64-bit, Trixie), 1920×1080 at 60 Hz and a single web menu set to reload every five seconds. The player ran with software rendering. These are observations from one display.

| v0.0.4 overnight test | Result |
|---|---:|
| Pi uptime at check-in | 13 h 32 min |
| Logged slide displays | 9,525 |
| Player PID changes across 811 one-minute samples | 0 |
| Maximum WebKit web processes sampled | 2 |
| Total system RAM used across samples | 472–552 MiB |
| Maximum swap used across samples | 0 MiB |

Separate v0.0.5 tests covered startup without HDMI, both ports, monitor power cycling, Wi-Fi loss and recovery, offline boot, and switching to v0.0.4 and back without rebooting. Portrait playback produced 1080×1920 screenshots. Check the rotation on your own mount. The overnight figures cover 1080p landscape only.

## Set up Google Sheets

1. Create a spreadsheet and name one tab per TV, such as `DisplayA` and `DisplayB`.
2. Under **Share → General access**, choose **Anyone with the link** and **Viewer**. Keep editing restricted to people who should control the displays. Every tab must be safe to share publicly.
3. Import [template.csv](template.csv) into the tab or copy the six headings below into row 1. Replace sample URLs with your own.
4. Select the **Start**, **End** and **Days** columns and choose **Format → Number → Plain text** before entering values. This keeps mixed dates, times and timestamps from disappearing during export.
5. Paste a public URL into each slide row. Use a direct image link for photos. A file-sharing preview link can put the site's toolbar and controls on the TV.

| URL | Seconds | Start | End | Days | Enabled |
|---|---:|---|---|---|---|
| https://example.com/menu | 15 | | | | TRUE |
| https://example.com/lunch.jpg | 10 | 11:00 | 14:00 | Wed,Thu,Fri | TRUE |
| https://example.com/winter.jpg | 12 | 2027-01-01 | 2027-03-31 | | TRUE |
| https://example.com/event | 20 | 2027-06-01 13:00 | 2027-06-01 17:00 | | TRUE |
| https://example.com/special.jpg | 10 | | | Sat,Sun | FALSE |

Use the ordinary Google Sheets URL or spreadsheet ID. The player selects the tab by `GMS_TAB`, even when the URL contains a different `gid`. By default, it checks for changes every 60 seconds. Sheet edits take effect automatically. Restart the player after changing `.env`.

## Schedule rules

A slide plays when **all** of its conditions match. To show a slide during two separate windows, add two rows with the same URL.

| Column | How it works |
|---|---|
| URL | Required. Use an HTTP or HTTPS link. Rows without a URL are skipped. |
| Seconds | Positive whole number. Leave blank for 15 seconds. |
| Start | First eligible date, time or timestamp. Leave blank for no lower limit. |
| End | Stop at this time or timestamp. A date on its own includes the entire day. Leave blank for no upper limit. |
| Days | English weekday names or three-letter abbreviations, separated by commas or spaces. Blank means every day. |
| Enabled | Blank or TRUE plays. FALSE skips the row. Google Sheets checkboxes work here. |

Use 24-hour times. A **date** such as `2027-01-31` or a **timestamp** such as `2027-01-31 13:00` sets a fixed boundary. A **time** such as `13:00` repeats daily.

- **Overnight.** `Fri` with `22:00` to `02:00` runs through 1:59 a.m. Saturday.
- **Mixed boundaries.** Start `2027-05-01` and End `14:00` plays before 2 p.m. each day from May 1 onward.
- **All day.** Leave both times blank. Equal daily times, reversed date ranges, unknown weekdays and invalid durations cause the player to skip the row.

The player loops in row order. A changed playlist restarts at the first eligible row. The next slide starts loading up to two seconds early and appears without a transition. A slow page may extend the previous slide, but an expired slide leaves the screen even if the next one is still loading.

Schedules use `America/New_York` by default, including daylight saving time. Check the Pi's clock after an offline power loss.

## Resolution and rotation

Set `GMS_ROTATION` to match how you physically mounted the TV, as viewed from the front. Keep the HDMI resolution in landscape order. The player handles the rotation for web pages, images and cached slides.

| TV mount | GMS_ROTATION | Display area at 1920×1080 |
|---|---|---|
| Landscape | `normal` | 1920×1080 |
| Turned 90° counterclockwise | `left` | 1080×1920 |
| Turned 90° clockwise | `right` | 1080×1920 |

For a portrait TV turned counterclockwise, use both settings together.

```ini
GMS_ROTATION=left
GMS_RESOLUTION=1920x1080
```

The default `auto` uses the TV's preferred HDMI mode at scale 1. To request a specific mode, use a supported size such as `1920x1080` or `3840x2160`. If [Sway](https://github.com/swaywm/sway) rejects the mode, the player logs a warning and keeps the current mode.

Images scale to fit without cropping or stretching. Black bars are expected when the image and screen have different proportions. For a full-screen portrait promotion on a 1080p TV, use a 1080×1920 image.

## Try it on Windows with WSL

Use WSL2 with Ubuntu 24.04 or Debian 13, and WSLg. The demo and tests are in the **source code**. Download and extract **Source code (zip)** from [GitHub Releases](https://github.com/mgroves/gmsSignage/releases) or use a Git checkout.

From a WSL terminal in the source directory, run the following.

```bash
bash install.sh wsl
bash demo.sh
```

The demo shows a live clock and a square image that alternate every three seconds. Press **Esc** to close the window. The demo starts a local web server on `127.0.0.1:8787` and stops it when you exit.

### Preview your own sheet

Edit `.env` as described in [step 2](#2-install-dependencies-and-configure-the-tv). Launch the player directly to use your spreadsheet.

```bash
/usr/bin/python3 player.py --check
/usr/bin/python3 player.py --windowed
```

With `auto`, previews open at 960×540 in landscape or 450×800 in portrait. An explicit resolution requests a window of that size. Windows may limit oversized windows. To try a 540×960 portrait preview without editing `.env`, run this command.

```bash
/usr/bin/python3 player.py --windowed --rotation left --resolution 960x540
```

WSL previews the layout. Check the actual HDMI mode and physical rotation on the Pi.

### Test offline playback

1. Run `bash demo.sh` with screenshots enabled and wait for two `Saved` messages.
2. Press **Esc** to stop the demo and its server.
3. Leave the server stopped. Run the player with the same rotation and resolution.

```bash
/usr/bin/python3 player.py --windowed --csv demo.csv
```

Both slides should appear from the cache. The clock will be frozen at the time of capture.

## Configuration reference

Command-line arguments take priority over environment variables, followed by the selected config file and then built-in defaults. Config files accept `KEY=value` lines, optional quotes and whole-line `#` comments.

| Setting | Command-line option | Default or purpose |
|---|---|---|
| `GMS_SHEET` | `--sheet` | Google Sheets URL or ID |
| `GMS_TAB` | `--tab` | Exact tab name. Required with a Google Sheet. |
| `GMS_CSV` | `--csv` | Local CSV as an alternative to Google Sheets |
| `GMS_REFRESH` | `--refresh` | 60 seconds between playlist checks |
| `GMS_TIMEZONE` | `--timezone` | `America/New_York` |
| `GMS_ROTATION` | `--rotation` | `normal`, `left` or `right` |
| `GMS_RESOLUTION` | `--resolution` | `auto` or `WIDTHxHEIGHT` |
| `GMS_SCREENSHOTS` | `--screenshots`, `--no-screenshots` | Enabled |
| `GMS_CACHE` | `--cache` | `~/.cache/gms-signage` |
| `GMS_WINDOWED` | `--windowed`, `--no-windowed` | Full screen by default |
| `GMS_CONFIG` | `--config` | Selects the config file, normally `.env` |

For example, to test another TV from the Pi console for one session, run

```bash
bash pi.sh --sheet 'YOUR_SHEET_ID' --tab 'TV 2' --rotation left --no-screenshots
```

To preview a different configuration file in WSL or list all available options, run

```bash
/usr/bin/python3 player.py --config counter.env --windowed
/usr/bin/python3 player.py --help
```

## Offline playback and cleanup

The player saves the last readable playlist in `~/.cache/gms-signage/`, separately for each spreadsheet and tab. If the download fails or the URL heading is missing, the player keeps the previous playlist. A valid sheet containing only headings clears the playlist. Invalid individual rows are skipped.

With screenshots enabled, the player saves a PNG the first time a slide displays successfully. It waits up to two seconds for rendering before capture. After 30 minutes, the next successful display refreshes the image. Only slides that have played successfully have an offline copy.

- If a page fails, returns an HTTP error or takes more than 12 seconds to load, the player tries the saved PNG. Failed URLs are retried after about a minute.
- Previews and TV playback have separate caches. Each rotation and explicit resolution has its own folder. A previous size can be used offline for the same rotation and playback mode.
- Setting `GMS_SCREENSHOTS=false` disables PNG capture, playback and cleanup. The playlist still caches.

**Before deployment**, let the Pi play a complete loop, disconnect the network and check the display. A page can return HTTP 200 while showing a login prompt, error or loading screen. That screen could become the saved image.

### Check offline recovery on the Pi

Use two different slides and let each play online with screenshots enabled. Check for PNGs in the TV cache for this tab and rotation. During a network outage, look for `Using cached PNG` in the logs and verify that both slides still alternate. On an offline boot the Pi needs a previously cached playlist, matching images and a correct clock. After reconnection, allow a playlist refresh and a slide change for live playback to resume.

### Automatic cleanup

The player checks for removed URLs after the first successful refresh, when the CSV changes and once a day. It records the first observed removal in `removed.json`. After 30 days, a successful refresh confirming that the URL is still missing allows the player to delete its screenshots across sizes, rotations and playback modes for that playlist.

Adding the URL back cancels the countdown. Disabled and seasonal slides remain protected while listed. Failed refreshes never trigger deletion. Cleanup leaves the playlist, other tabs and unrelated files alone. Missing cache directories are recreated on the next successful write. No cron job is needed.

## Maintenance

Run these commands as the display user. Run player scripts from `~/gms-signage/current` and the updater from `~/gms-signage`.

| Task | Command or shortcut |
|---|---|
| View live Pi logs | `journalctl -t gms-signage -f` |
| Check cached disk usage | `du -sh ~/.cache/gms-signage` |
| Show the installed release number | `cat ~/gms-signage/current/VERSION` |
| Exit to the Pi console | **Ctrl+Alt+Q** |
| Close a WSL preview | **Esc** |
| Disable startup | `bash ~/gms-signage/update.sh --disable-autostart` |
| Enable startup | `bash ~/gms-signage/update.sh --enable-autostart` |

These commands remove or restore the GMS Signage block in the Bash login profile. They take effect at the next local console login or reboot and leave the current display running. Enabling startup also clears an existing `~/.stop-gms-signage` pause file. Neither command changes the Pi's console auto-login setting.

If the player quits while Sway is running, the launcher retries after three seconds. To remove automatic login too, disable console auto-login in `sudo raspi-config`.

### Updating a Pi

Updates are manual. Publishing a release leaves running displays alone. Connect over SSH as the display user and run one of these commands.

| Task | Command |
|---|---|
| Compare the selected version to the latest stable GitHub release | `bash ~/gms-signage/update.sh --check` |
| Install the latest stable release | `bash ~/gms-signage/update.sh` |
| Select a specific version | `bash ~/gms-signage/update.sh v0.0.6` |
| Switch back to the previous local release | `bash ~/gms-signage/update.sh --rollback` |

The updater downloads new releases from `mgroves/gmsSignage`, verifies the SHA-256 checksum and version, checks script syntax and runs the installer if it changed. Enter your sudo password if prompted for packages. Run the updater itself as the display user. It changes the `current` link only after preparation succeeds and requests a restart of the managed display session. Expect a brief interruption. The updater checks for a responsive Sway session belonging to the selected release. If it cannot confirm one, check HDMI and the log before rebooting. When no TV is connected, waiting is expected.

Verify the [display and logs](#5-verify-playback) after switching. The updater does not check the physical screen. If playback fails, run the rollback command above. Rollback works offline and changes the application version only. It leaves system packages, the shared `~/gms-signage/.env` and the cache untouched. Earlier versions stay in `~/gms-signage/releases/`. The launcher and updater at `~/gms-signage/update.sh` stay independent of the selected release.

#### Refresh the updater on an existing managed Pi

Existing installations keep a separate copy of `update.sh`. For the quieter downloads and restart checks, first select v0.0.6 with your existing updater. It may still print the old IPC warning. Verify that the new release is selected before replacing the standalone script. Run as the display user.

```bash
cd "$HOME/gms-signage" &&
bash ./update.sh v0.0.6 &&
test "$(cat current/VERSION)" = v0.0.6 &&
bash -n current/update.sh &&
install -m 700 current/update.sh update.sh.new &&
mv -f update.sh.new update.sh
```

This replaces the updater in one rename. Keep the existing login hook and shared configuration. New installations initialized with v0.0.6 already have the revised updater.

#### One-time setup for v0.0.1 or v0.0.2

Skip this if you already ran `--init`. To keep the original version as a rollback option, download and extract v0.0.6 or later using [step 1](#1-download-and-verify-the-release). From that newly extracted folder run the following, substituting your existing installation path for `OLD`.

```bash
OLD="$HOME/gms-signage-v0.0.1"
bash update.sh --init "$OLD" &&
bash "$HOME/gms-signage/update.sh" v0.0.6
```

The initializer copies the old release and its .env, keeps the original directory, backs up the Bash profile if present, and replaces the old GMS startup block. An existing `~/gms-signage` directory prevents initialization. If you use a local CSV or other custom files, copy those separately and use absolute paths in the shared configuration. After the update succeeds, reboot once to start the managed launcher. Future releases use the shorter commands above.

## Troubleshooting

| Symptom | What to check |
|---|---|
| **No Slides Configured Yet** | Run `/usr/bin/python3 player.py --check`. Check the URL heading, tab name, sharing, schedule and clock. If rows appear, check the individual pages and logs. |
| Blank or incorrect screenshot | Open the URL in a private browser window. Check for login prompts, sharing controls or slow JavaScript. |
| WSL window won't open | Confirm WSLg is running and `DISPLAY` or `WAYLAND_DISPLAY` is set. For rendering problems, try `WEBKIT_DISABLE_DMABUF_RENDERER=1 bash demo.sh`. |
| Waiting for an HDMI display | Check the cable and input. Run `cat /sys/class/drm/card*-HDMI-A-*/status` and look for `connected`. |
| Broken pipe during a display change | GTK can report this when Sway closes. Check the surrounding HDMI, keyboard or update messages. For unexpected exits check the player status and signal. |
| Pi boots to a prompt | Check console auto-login, the installation path and whether `~/.stop-gms-signage` exists. Run `bash ~/gms-signage/update.sh --enable-autostart` and reboot to restore startup. |
| TV goes to sleep | Check the TV's own power settings. The Pi session hides the pointer, disables console blanking and starts no idle manager. |

For the active HDMI mode and recent startup logs, see [Verify playback](#5-verify-playback).

## Running tests

The [Tests workflow](https://github.com/mgroves/gmsSignage/actions/workflows/tests.yml) runs on branch pushes and pull requests. You can also start it manually under **Actions → Tests → Run workflow**. The badge above shows the status of `main`.

From a Git checkout on Linux or WSL, run the same checks locally with Python 3.11, 3.12 or 3.13 and Bash:

```bash
python3 -m unittest discover -v
(for script in ./*.sh; do
    bash -n "$script" || exit 1
done)
```

The unit tests run without a TV or desktop. CI checks Bash syntax once and runs the Python suite on all three versions. Check HDMI recovery, rotation and actual playback on a Pi before deployment.

## Publish a release

These steps are for maintainers working from a Git checkout. The [release workflow](https://github.com/mgroves/gmsSignage/blob/main/.github/workflows/release.yml) runs when you push a tag matching `vMAJOR.MINOR.PATCH`. A push to `main` alone doesn't publish a release.

### 1. Test, commit and push to main

Run the tests from the source directory. Review the staged files before committing. Keep your local `.env` out of Git.

```bash
/usr/bin/python3 -m unittest
git add .
git diff --cached --stat
git commit -m "Describe your changes"
git push origin main
```

### 2. Tag the release

Use an unused version number. For example, starting from `v1.0.0`, use `v1.0.1` for a fix, `v1.1.0` for a backward-compatible feature or `v2.0.0` for a breaking change.

```bash
git tag v0.0.7
git push origin v0.0.7
```

### 3. Verify the build

Check [GitHub Actions](https://github.com/mgroves/gmsSignage/actions) for the **Release GMS Signage** run. It runs the tests, checks shell syntax, packages the Pi files and writes the release tag to `VERSION`. It then publishes the tarball, SHA-256 checksum and release notes on [GitHub Releases](https://github.com/mgroves/gmsSignage/releases).

If no run appears, confirm that the tag reached GitHub and that the tagged commit contains the workflow.

```bash
git ls-remote --tags origin refs/tags/v0.0.7
git show v0.0.7:.github/workflows/release.yml
```

If the tag is missing remotely, push it. If the tagged commit needs a fix, commit the change and use a new version. Never move a published release tag.

## License

See [LICENSE](LICENSE) for the terms that apply to this version.
