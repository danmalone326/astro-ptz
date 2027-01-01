# Installation

This guide targets Raspberry Pi OS and Debian-like Linux with Python 3.10 or newer. The intended production layout puts the application and its virtual environment in /opt/astro-ptz, with mutable state in /var/lib/astro-ptz. A dedicated non-root astro-ptz service account runs the short-lived systemd executor; application code and mutable state remain separate.

## 1. Prerequisites

Install Git and Python with virtual-environment support. On Debian or Raspberry Pi OS:

~~~bash
sudo apt update
sudo apt install git python3 python3-venv
~~~

The project installs its Python dependencies into its own virtual environment. Do not install astro-ptz dependencies globally.

## 2. Create the service account

Create the non-root service account and its state home:

~~~bash
sudo useradd --system --home /var/lib/astro-ptz --create-home astro-ptz
~~~

The shipped service runs as this account, not as root. /var/lib/astro-ptz is the production writable location for astronomy, schedule, calibration, executor, and pause state. Development may use a different account, but the production instructions below assume astro-ptz.

## 3. Install the application

Clone the repository into the production location, make the service account own the application and state directories, then create its project-local virtual environment:

~~~bash
sudo git clone https://github.com/danmalone326/astro-ptz /opt/astro-ptz
sudo chown -R astro-ptz:astro-ptz /opt/astro-ptz /var/lib/astro-ptz
sudo -u astro-ptz python3 -m venv /opt/astro-ptz/.venv
~~~

Install the runtime package in editable mode from the checkout:

~~~bash
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/pip install -e /opt/astro-ptz
~~~

For development or test dependencies on that host, use the optional development extra instead:

~~~bash
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/pip install -e '/opt/astro-ptz[dev]'
~~~

## 4. Create the private configuration

Copy the committed safe example and edit the private local file with your preferred editor:

~~~bash
sudo -u astro-ptz cp /opt/astro-ptz/config/astro_ptz.example.py \
                     /opt/astro-ptz/config/astro_ptz.py
sudo -u astro-ptz nano /opt/astro-ptz/config/astro_ptz.py
~~~

Set the astronomy provider, latitude and longitude, camera host/port/user/password/profile token, and production state directory:

~~~python
STATE_DIRECTORY = "/var/lib/astro-ptz"
~~~

Also review framing, target preference, movement and refresh cadence, and calibration/verification tolerances as appropriate for the installation. See [CONFIGURATION.md](CONFIGURATION.md) for the complete settings guide.

## 5. Astronomy data provider setup

The example/default provider in the supplied configuration is:

~~~text
https://api.sunrise-sunset.org/v2
~~~

It supports solar scheduling and provides moonrise time, but not the moonrise azimuth required to point the camera. With this provider, moonrise capture is skipped diagnostically while solar scheduling continues normally.

The optional enhanced compatible provider, [sun-moon-api](https://github.com/danmalone326/sun-moon-api), adds moonrise azimuth and enables moonrise camera targeting. It is not required for solar scheduling.

## 6. Verify astronomy data

The following commands may contact the astronomy provider and write local state. They do not contact or move the camera.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    astronomy refresh

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    astronomy show

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    schedule build

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    schedule show
~~~

A successful refresh caches the rolling date window. A successful build stores a valid continuous schedule. Use --json when full diagnostic detail is useful.

## 7. Verify ONVIF connectivity

These commands contact the configured camera but do not move it.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz info

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz profiles

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz position

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz capabilities
~~~

If the camera exposes several media profiles, set CAMERA_PTZ_PROFILE_TOKEN in the private configuration to select one explicitly. Otherwise the adapter selects its configured/default profile behavior.

## 8. Calibration workflow

A camera's real-world azimuth does not directly equal its ONVIF pan coordinate. Build a calibration from several recognizable directions:

1. Aim the camera manually using its UI, or use an explicit CLI movement command.
2. Identify a landmark or direction with a known azimuth.
3. Record the current camera position against that observed azimuth.
4. Repeat for multiple points distributed around the useful viewing range.
5. Inspect the points, fit the model, and test read-only resolution.

calibration-add reads the current reported camera position. calibration-fit queries the camera's reported pan range.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz calibration-add --azimuth 123.4 --note "known landmark"

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz calibration-show

/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz calibration-fit
~~~

resolve-azimuth uses the saved calibration model and does not contact or move the camera.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz resolve-azimuth 123.4
~~~

**MOVES CAMERA:** ptz move-absolute sends an absolute ONVIF movement command. Use it only after understanding the camera coordinate ranges and surroundings.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ptz move-absolute --pan PAN --tilt TILT --zoom ZOOM
~~~

Do not put private calibration values in documentation or source control.

## 9. Configure framing and target preference

PTZ_FRAMING provides independent tilt and zoom for sunrise, sunset, and moonrise. ASTRO_TARGET_AZIMUTH_MIN_DEGREES and ASTRO_TARGET_AZIMUTH_MAX_DEGREES set an automatic target-azimuth preference before calibration. They are not physical camera, ONVIF capability, or calibration limits.

A standard provider without moonrise azimuth will not produce moonrise camera targets, so moonrise framing may not be used. See [CONFIGURATION.md](CONFIGURATION.md) for configuration examples and meanings.

## 10. Inspect the current planned target

**SAFE / NO CAMERA:** schedule current selects and resolves the current schedule target but does not contact or move the camera.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    schedule current
~~~

**CAMERA CONTACT / NO MOVEMENT:** schedule apply-current without --move reads the actual camera position and compares it with the plan. It does not move the camera.

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    schedule apply-current
~~~

schedule show and schedule resolve-ptz are also safe planning/inspection commands; see [CLI.md](CLI.md) for options.

## 11. Perform one explicit movement test

**MOVES CAMERA:** Once astronomy, calibration, and current planning are correct, issue one deliberate manual movement:

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    schedule apply-current --move
~~~

The default is compatibility-safe pan-only movement, preserving the camera's currently reported tilt and zoom.

**MOVES CAMERA:** To send the planned pan, tilt, and zoom together in one AbsoluteMove:

~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    schedule apply-current --move --axes all
~~~

--no-wait returns after the one move without verification. Movement at a historical --at timestamp additionally requires --allow-historical-time. See [CLI.md](CLI.md) before using either option.

## 12. Install systemd units

Install the repository units into the normal system-unit directory, then reload and enable the timer:

~~~bash
sudo install -m 0644 \
    /opt/astro-ptz/deploy/systemd/astro-ptz-executor.service \
    /etc/systemd/system/astro-ptz-executor.service
sudo install -m 0644 \
    /opt/astro-ptz/deploy/systemd/astro-ptz-executor.timer \
    /etc/systemd/system/astro-ptz-executor.timer
sudo systemctl daemon-reload
sudo systemctl enable --now astro-ptz-executor.timer
~~~

The shipped service has User=astro-ptz, WorkingDirectory=/opt/astro-ptz, and an ExecStart that uses the project virtual environment and private configuration. It is Type=oneshot. Its timer creates a one-minute heartbeat; it does not itself define movement or astronomy-refresh policy.

## 13. Verify autonomous operation

Check both systemd and application status:

~~~bash
systemctl list-timers astro-ptz-executor.timer
systemctl status astro-ptz-executor.timer
systemctl status astro-ptz-executor.service
journalctl -u astro-ptz-executor.service

sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    executor status
~~~

The timer should remain active. The oneshot service can show inactive (dead) between successful invocations; that is normal. Application configuration, not the timer's one-minute frequency, controls actual movement and astronomy-refresh cadence.

**MOVES CAMERA WHEN DUE:** executor run may move the camera once when its movement cadence is due. It moves before slow astronomy maintenance and has no autonomous correction loop.

## 14. Pause and resume

Pause as the service account:

~~~bash
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    executor pause
~~~

Resume with:

~~~bash
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    executor resume
~~~

Pause blocks autonomous movement only. Astronomy maintenance and manual commands remain available. Paused cycles do not advance movement cadence; after resume, the next due movement cycle can run.

## 15. Logs and diagnostics

Start with the journal and the concise application status:

~~~bash
journalctl -u astro-ptz-executor.service
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py executor status
~~~

Use astronomy show for provider/cache/stale-state information, schedule show for persisted schedule status, and --json for full diagnostics. Provider failures normally appear in astronomy state; ONVIF failures in PTZ or executor output; calibration errors in calibration-fit output; lock overlap as already_running; and stale astronomy in astronomy show or status.

For a move that fails verification, compare the requested coordinates with the final readings and per-axis errors in the executor journal. The log for that run reports whether polling timed out and flags unavailable readings.

## 16. Updating astro-ptz

Use a controlled upgrade sequence:

1. Pause the executor.
2. Optionally stop the timer during the upgrade.
3. Update the checkout and refresh the environment.
4. Run offline validation.
5. Reload systemd (only necessary if installed unit files changed).
6. Re-enable or resume automation and inspect status/journal.

~~~bash
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py executor pause
sudo systemctl stop astro-ptz-executor.timer
sudo -u astro-ptz git -C /opt/astro-ptz pull --ff-only
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/pip install -e /opt/astro-ptz
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py --version
sudo systemctl daemon-reload
sudo systemctl enable --now astro-ptz-executor.timer
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py executor resume
~~~

If the installed unit files did not change, daemon-reload is not required. If the timer was left active, do not forget to resume the executor after checking the upgrade.

## 17. Disable automation

Disable scheduled execution without deleting configuration or persistent state:

~~~bash
sudo systemctl disable --now astro-ptz-executor.timer
~~~

This stops the timer but retains astronomy, schedule, calibration, executor, and pause state.

## 18. Remove systemd automation

Remove only the installed systemd units and reload systemd. The application and its state remain untouched:

~~~bash
sudo systemctl disable --now astro-ptz-executor.timer
sudo rm /etc/systemd/system/astro-ptz-executor.service
sudo rm /etc/systemd/system/astro-ptz-executor.timer
sudo systemctl daemon-reload
~~~

## 19. Full uninstall

Full removal is intentionally separate from disabling automation. First disable the timer and remove installed units as above. Then, only if the data is no longer needed:

~~~bash
sudo rm -rf /opt/astro-ptz
sudo rm -rf /var/lib/astro-ptz
sudo userdel astro-ptz
~~~

Removing /var/lib/astro-ptz deletes persistent astronomy, schedule, calibration, executor, and pause state. Omit that command to preserve data. Consider an archive or backup before removal.

## 20. Common issues

- **Permission denied under /var/lib/astro-ptz:** confirm the directory exists and is owned by astro-ptz:astro-ptz, and run manual production commands as that account.
- **Wrong configuration path:** use the explicit --config /opt/astro-ptz/config/astro_ptz.py path shown above.
- **Camera authentication or profile failure:** recheck the host, port, credentials, and optional CAMERA_PTZ_PROFILE_TOKEN; use ptz info, profiles, and capabilities before attempting movement.
- **Calibration fit failure:** collect additional well-distributed landmark observations, inspect calibration-show, and ensure the camera reports an absolute pan range.
- **Service appears inactive:** the executor service is Type=oneshot and normally becomes inactive (dead) after a successful run; the timer should remain active.
- **Timer active but no movement:** check executor status. Movement may be not due, paused, or have no active schedule segment; astronomy maintenance can still run.
- **Astronomy provider unavailable:** inspect astronomy show and journal output. A failed refresh preserves usable cached data when possible.
- **Moonrise time but no moonrise capture:** standard Sunrise-Sunset.org v2 does not provide moonrise azimuth; use an enhanced compatible provider if moonrise pointing is required.
