# Pi Eco Indicator v3 roadmap

Make a standalone energy display easy to install and maintain on a Raspberry Pi Zero 2 W running Raspberry Pi OS Lite (Trixie). Keep direct access to the public APIs, local SQLite storage and support for existing Blinkt! and Inky pHAT users.

Work in small, reviewable commits. Keep refactoring separate from behaviour changes. When fixing a bug, update its characterisation test in the same commit and explain the change in the expected result.

## 1. Establish the baseline

- [x] Run Pylint and unittest independently in GitHub Actions. The initial suite has 25 tests covering configuration, offline API responses, SQLite, command-line scripts and displays.
- [x] Upload 11 PNG previews per successful baseline run. Inky previews capture the Pillow frames sent to the driver. The Blinkt! preview illustrates the requested LED colours at full brightness. [#31](https://github.com/jerbzz/pi-eco-indicator/issues/31)
- [x] Preserve [all 11 reference images](tests/baseline) from commit `b997932` on Windows with Python 3.11 and Pillow 9.5.0. Compare decoded pixels on every run. Tests also check rotation, ink indices, border and LED commands.
- [x] Record the two exceptions in the error-only Pylint pass for `eco_indicator.py`. E0606 covers mode-dependent values in Blinkt! and forecast rendering and resolution-dependent scaling in both Inky renderers. Remove it as those branches gain explicit fallbacks. E0611 affects dynamically exported `RobotoMedium` and `RobotoBlack`. The full pass still reports both diagnostics.

From the repository root, run `uv venv --python 3.11`, then `uv pip install -r tests/requirements.txt`. On OneDrive add `--link-mode copy` to the install command. Run `.venv/Scripts/python.exe -m unittest discover -s tests -v -b` on Windows or `.venv/bin/python -m unittest discover -s tests -v -b` on Linux. No GPIO libraries are needed.

Compare the generated `test-images/` with the references before accepting rendering changes. The automated check allows up to 5% changed pixels for font rasterisation differences. Review small labels separately. Only replace a reference after reviewing and explaining an intentional visual change.

## 2. Restore compatibility with current Python and Pillow

- [ ] Replace the Tracker date label's `ImageDraw.textsize()` call in `update_inky_tracker()`. Pillow deprecated it in 9.2.0 and removed it in 10.0.0. Use a centred text anchor or account for both offsets returned by `textbbox()`. Check horizontal centring and vertical alignment against the baseline. [Pillow migration guide](https://pillow.readthedocs.io/en/stable/deprecations.html#font-size-and-offset-methods)
- [ ] Replace the platform-specific `%-d` date formatting with a portable unpadded day. Test single- and double-digit dates on Windows and Linux.
- [ ] Remove the temporary Pillow 9.5.0 pin once previews match. Run the suite on the Python version shipped with Trixie and verify the current Inky driver on real hardware. [#28](https://github.com/jerbzz/pi-eco-indicator/issues/28)
- [ ] Reproduce the black background fault on the affected Inky model. Compare palette indices, driver output and a photograph of the physical display. [#38](https://github.com/jerbzz/pi-eco-indicator/issues/38)

**Checkpoint** — All four Inky modes render on current Pillow. Compare both orientations at 212 × 104 and 250 × 122, including Tracker with partial tomorrow data.

## 3. Simplify the update path and protect cached data

- [ ] Introduce one update command that loads configuration, reads the cache, fetches missing or overdue data, then renders. Keep the existing scripts and `--conf` option working during migration.
- [ ] Separate configuration, API access, SQLite queries, calculations and display rendering into small modules. Keep hardware imports inside the hardware-specific code. Let the command-line entry point handle errors and exit codes.
- [ ] Identify cached readings by source, product, region and UTC start time. Store the end time explicitly. Import and export currently overwrite each other, and Tracker can read unrelated rows. Keep legacy data intact and refetch rows whose origin cannot be determined.
- [ ] Filter by the selected dataset and validity period. Order rows explicitly and use named fields instead of positional tuple indices. Test mode and region changes, including a switch while offline. [#25](https://github.com/jerbzz/pi-eco-indicator/issues/25)
- [ ] Centralise Octopus product codes. Check the actual import, export and Tracker products against the API. Resolve the unused `AgileCap` setting and document how old configurations map to products.
- [ ] Cap retry delays and total elapsed time. The current 15 exponential sleeps can total over nine hours. Retry temporary failures, report permanent errors promptly and keep valid cached readings available.
- [ ] Handle partial and empty responses, including carbon feeds with fewer than 48 entries. Remove the fixed index used in the import summary. Close files and database connections on every exit path.

**Checkpoint** — Repeated imports are safe. Switching between tariffs and regions cannot show another dataset's values. A failed refresh uses valid cached data or shows an explicit no-data state. [#21](https://github.com/jerbzz/pi-eco-indicator/issues/21)

## 4. Correct calculations and display behaviour

- [ ] Use timezone-aware UTC timestamps for calculations and convert to UK time for display. Test both clock changes, midnight, expired slots and the current half-hour. [#18](https://github.com/jerbzz/pi-eco-indicator/issues/18)
- [ ] Use one calculation for cheapest import, lowest carbon and highest export periods. Consider all `n - k + 1` complete windows. The current loops omit the final two starts. Test exact-length forecasts, gaps, ties and insufficient data.
- [ ] Derive graph bars and hour labels from the same slot timestamps. Check the graph horizon against the statistics and review the dashed average, which currently drops the six highest readings. Cover negative prices and zero-only forecasts. [#8](https://github.com/jerbzz/pi-eco-indicator/issues/8)
- [ ] Validate `DataDuration` against its own 12–48 hour range. It currently checks `HighPrice`. Handle missing and malformed options consistently. Resolve the documented versus actual behaviour at the high-value threshold.
- [ ] Fix Blinkt! export mode looking up a missing `Export` key in the supplied palette. Define behaviour below the lowest threshold, for incomplete LED groups and for unsupported Tracker mode.
- [ ] Make demo data independent of SQLite and the network. Support Inky previews and Blinkt! without attached hardware. Keep drawing logic shared between previews and physical displays.

**Checkpoint** — Update the tests that deliberately capture each old behaviour as its fix lands. Review all PNGs and verify the physical displays against the same inputs.

## 5. Deliver a single-command Pi installation

- [ ] Provide a repeatable installer that creates a virtual environment, installs dependencies for the chosen display, checks hardware interfaces and runs a display test. Prefer prebuilt packages on the Zero 2 W. [#37](https://github.com/jerbzz/pi-eco-indicator/issues/37)
- [ ] Ask only for the display, mode and applicable region or tariff. Read YAML in Python once, remove shell parsing with `eval` and preserve existing settings on upgrades.
- [ ] Replace staggered cron jobs and fixed sleeps with a systemd oneshot service and timer. Refresh the display at slot boundaries and fetch only when needed. Run unprivileged, log to the journal and prevent duplicate schedules during migration.
- [ ] Document fresh installation, upgrades, rollback and troubleshooting. Correct the example region, Linux paths, editor instructions and dependency guidance. [#36](https://github.com/jerbzz/pi-eco-indicator/issues/36)

**Release check** — On a clean Zero 2 W with Trixie Lite, install each display separately, reboot, disconnect and restore Wi-Fi, change mode, then repeat the installer. Verify automatic updates, preserved settings and a single active schedule. Record tested OS, Python, Pillow and display driver versions.

## Deferred

Keep Home Assistant and MQTT optional future work. Revisit them if a specific use case needs external data or remote control. The standalone release requires neither a broker nor a continuously running application.
