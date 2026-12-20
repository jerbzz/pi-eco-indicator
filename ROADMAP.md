# Pi Eco Indicator v3 roadmap

Make a standalone energy display easy to install and maintain on a Raspberry Pi Zero 2 W running Raspberry Pi OS Lite (Trixie). Keep direct access to the public APIs, local SQLite storage and support for existing Blinkt! and Inky pHAT users.

Work in small, reviewable commits. Keep refactoring separate from behaviour changes. When fixing a bug, update its characterisation test in the same commit and explain the change in the expected result.

## 1. Establish the baseline

- [x] Run Pylint and unittest independently in GitHub Actions. The initial suite has 25 tests covering configuration, offline API responses, SQLite, command-line scripts and displays.
- [x] Upload 11 PNG previews per successful baseline run. Inky previews capture the Pillow frames sent to the driver. The Blinkt! preview illustrates the requested LED colours at full brightness. [#31](https://github.com/jerbzz/pi-eco-indicator/issues/31)
- [x] Preserve [all 11 reference images](tests/baseline) from commit `b997932` on Windows with Python 3.11 and Pillow 9.5.0. Compare decoded pixels on every run. Tests also check rotation, ink indices, border and LED commands.
- [x] Record the two exceptions in the error-only Pylint pass for `eco_indicator.py`. E0606 covers mode-dependent values in Blinkt! and forecast rendering and resolution-dependent scaling in both Inky renderers. Remove it as those branches gain explicit fallbacks. E0611 affects dynamically exported `RobotoMedium` and `RobotoBlack`. The full pass still reports both diagnostics.

From the repository root, run `uv venv --python 3.11`, then `uv pip install -r tests/requirements.txt`. On OneDrive add `--link-mode copy` to the install command. Run `.venv/Scripts/python.exe -m unittest discover -s tests -v -b` on Windows or `.venv/bin/python -m unittest discover -s tests -v -b` on Linux. No GPIO libraries are needed.

Compare the native `test-images/` with the references before accepting rendering changes. For automated comparison, render with Pillow's BASIC text layout as used for the references. Allow up to 1% changed pixels for font rasterisation differences. Review small labels separately. Only replace a reference after reviewing and explaining an intentional visual change.

## 2. Restore compatibility with current Python and Pillow

- [x] Centre the Tracker date with Pillow's middle-ascender anchor. Check the header bounds on both pHAT sizes. On Windows the 11 previews matched exactly on Pillow 9.5.0 and differed by less than 0.1% per frame on Pillow 13.0.0.
- [x] Use a portable unpadded Tracker day. Verified 5 and 12 January on Windows and Linux at both display sizes.
- [x] Remove the Pillow 9.5.0 pin. The 27 tests pass on Windows with Python 3.11 and Pillow 13, and Python 3.13 with both Pillow 11.1 and 13. CI covers Linux on Python 3.11, 3.13 and 3.14 and Windows on 3.13. One Ubuntu job pairs [Python 3.13](https://packages.debian.org/trixie/python3) with [Pillow 11.1](https://packages.debian.org/trixie/python3-pil) to match Trixie's versions.
- [ ] On Raspberry Pi OS Lite (Trixie), verify driver installation and actual refreshes on each pHAT with the same inputs as the previews. Record the Python, Pillow and Inky versions. [#28](https://github.com/jerbzz/pi-eco-indicator/issues/28)
- [x] Compare SSD1608 and four-colour JD79661 palette mappings. Inky 2.8.0's real `set_image()` preserved all visible indices in 42 frames across the original pHAT, SSD1608 and JD79661 with both Pillow 11.1 and 13. The [driver check](tests/check_inky.py) mocks GPIO and EEPROM and stops before hardware refresh.
- [ ] Reproduce [#38](https://github.com/jerbzz/pi-eco-indicator/issues/38) on the affected pHAT. Record the EEPROM variant and driver version, then compare the saved frame, driver buffer and a photograph. The offline check did not reproduce a black background.

**Offline checkpoint** — The suite produces 30 PNGs. It compares normal and inverted output pixel for pixel at 212 × 104 and 250 × 122 for carbon, import, export and four Tracker cases (both prices, electricity only, gas only or neither). The remaining two previews cover a late cheap period and Blinkt!.

To repeat the extra driver check in a development environment, run `uv pip install --no-deps inky==2.8.0 numpy` then `python -m unittest discover -s tests -p check_inky.py -v -b` with that environment active. This deliberately omits Pi dependencies and is only for offline tests.

## 3. Simplify the update path and protect cached data

- [x] Extract YAML loading and display calculations. Preserve the existing window bounds and dashed line behaviour until Phase 4.
- [x] Check the public feeds on 20 December 2026 in region B. Import and export returned current rates. Both fuels on `SILVER-VAR-22-10-21` returned no rates. Both on `SILVER-26-12-18` returned current rates. Regional and national carbon responses were empty, so successful carbon parsing was tested with fixtures.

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
