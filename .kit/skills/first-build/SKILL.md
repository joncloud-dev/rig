---
name: first-build
description: Start or extend nRF Connect SDK firmware and get it to a verified build for the user's board. Use for requests like "blink an LED on my DK", "add BLE / a sensor / LTE / Wi-Fi", "make a new app for nRF54L15", "port this app to my board", or adding a build variant to project/sample.yaml.
---

# From idea to verified build

Run rig commands with `--json` and read the result from stdout; build output goes to stderr.

1. Establish the board, application goal, and one observable behavior. Use the board's full west target including qualifiers, such as `nrf5340dk/nrf5340/cpuapp`. Inspect local board definitions for the hardware revision, supported runners, and pin assignments.
2. Find a relevant example, driver, binding, or Kconfig definition in the workspace's `nrf/`, `zephyr/`, and `modules/`. Use the smallest application change that demonstrates the requested behavior.
3. Keep source and build settings under `project/`. Name reusable configurations `app.<board>.<purpose>` in `sample.yaml` and declare the full target in `platform_allow`. Put reusable Kconfig fragments in `config/` and devicetree overlays in `boards/`.
4. List variants with `west rig-build --json`, then build one with `west rig-build <variant> --json`. The summary gives `build_dir` and `exit_code`. Confirm the intended features in the generated devicetree and Kconfig, as described in the troubleshoot skill. Run `west rig-check --json` where the project defines variants.
5. Record the variant, board, command, result, and relevant source or build files. If the user is testing on hardware, name the expected observation and report what the hardware actually showed. Capture output with `west rig-logs uart --duration 10 --json` or `west rig-logs rtt ... --duration 10 --json`. Without `--duration` or `--lines`, rig-logs streams until interrupted.
