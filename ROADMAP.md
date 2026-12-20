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
- [x] Check the public feeds on 20 December 2026 in region B. Import and export returned current rates. Both fuels on `SILVER-VAR-22-10-21` returned no rates. Both on `SILVER-26-12-18` returned current rates. Current regional and national carbon responses were empty. Both historical API requests for 12 January 2026 returned 97 usable readings.
- [x] Add `python update.py` to load settings, refresh missing or overdue data and render. Keep the separate store, display and clear commands and `--conf`.
- [x] Separate configuration, feed access, SQLite, calculations and rendering. Hardware imports remain in the display module. The CLI reports errors and owns exit status.
- [x] Key the disposable cache by source, product, region and UTC start time. Store the end time explicitly. Start with an empty `readings` table and fetch fresh data. No migration.
- [x] Select the current interval and subsequent contiguous readings in UTC order. Render named fields. Test offline mode, region and product changes and expiry during a request. [#25](https://github.com/jerbzz/pi-eco-indicator/issues/25)
- [x] Centralise Octopus product codes in `feeds.py`, retire the unused `AgileCap` option and document [defaults and overrides](README.md#octopus-product-selection).
- [x] Limit network waits to 20 seconds per update, shared between Tracker fuels. Retry transient failures up to twice with one and two second delays. Keep valid cached readings.
- [x] Handle partial and empty feeds. Report the latest end time from usable rows. Close configuration files, responses and database connections on success and failure.

**Phase 3 checkpoint** — The 44 tests cover repeated imports, delayed responses, individual Tracker fuel failures and offline switches. A failed refresh uses matching valid data or shows "No current data" on Inky and clears Blinkt! LEDs. The combined command was exercised against live feeds with temporary SQLite storage and a simulated Inky. [#21](https://github.com/jerbzz/pi-eco-indicator/issues/21)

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
