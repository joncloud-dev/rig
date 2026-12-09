---
name: flash-and-observe
description: Flash a built Zephyr or nRF Connect SDK variant to connected hardware with any west runner and check what the device does. Use for "flash it", "run it on my board", "does it work on the DK", "what is the device printing", or any step that needs UART or RTT output from real hardware, whether the probe is a J-Link, CMSIS-DAP, ST-Link, or another west-supported debugger.
---

# Flash and observe

Run rig commands with `--json` and read the result from stdout; build output goes to stderr. Follow the hardware rules in `project/.kit/WORKFLOW.md`.

1. Name the variant, its build directory, and the observation that would show it works, such as a log line, an LED, or an advertising name. Build first with `west rig-build <variant> --json` if the build is missing or older than the source.
2. Choose the runner. Each image's `zephyr/runners.yaml` names the default `flash-runner` and `debug-runner` and lists the runners the board supports. With sysbuild, `domains.yaml` in the build directory gives the images and flash order, and `west flash` programs all of them. Keep the default unless the connected probe needs another runner: a J-Link suits `jlink` or `nrfutil`, a CMSIS-DAP or DAPLink probe suits `pyocd` or `openocd`, and `probe-rs` covers the probes it lists. Use only a runner listed in `runners.yaml`, and read its options and erase behavior with `west flash --context -r <runner> -d <build-dir>`.
3. Select the device. Run `west rig-doctor --json` and read `probes`, which lists the probes each installed tool can see, and `serial_ports`.
   - A tool that returns `error` has an unknown inventory, not an empty one. Report the error before concluding that no board is connected.
   - If no suitable probe is listed, stop and ask the user to connect and power the board.
   - Use a probe the user named, and never substitute another one. Otherwise, choose a probe only when exactly one matches the board. If several match, ask.
   - A probe serial is not a serial port. Refresh the doctor output before acting if the hardware may have changed.
4. Flash with `west flash -d <build-dir> --no-rebuild -r <runner> --dev-id <probe-id>`. `--no-rebuild` keeps the artifacts you checked. The probe ID is the J-Link serial for `jlink` and `nrfutil`, the `unique_id` for `pyocd`, and the `dev_id` that rig-doctor gives for `probe-rs`, in the form `VID:PID:<Serial>`. If `west flash --context` shows no `--dev-id` for the runner, use the runner's own option to select the probe. If flashing fails because the device is protected, report the original error and follow the erase rules in the workflow before any recovery.
5. Capture output from before the reset, because boot output is printed once. Start the capture in the background with a limit, then flash; flashing resets the device.
   - **UART:** `west rig-logs uart --port <port> --duration 15 --json`. The console is the `zephyr,console` chosen node in the build's `zephyr.dts`. Pick the port whose USB serial matches the probe in `serial_ports`, never by its host number. On Nordic DKs the console is the first of the probe's ports on the nRF52840 DK, and the second on the nRF5340 DK v2 and the nRF54L15 and nRF54LM20 DKs. Only one process can hold a port, so stop one capture before starting another.
   - **RTT:** confirm `CONFIG_USE_SEGGER_RTT=y` and an RTT log backend in `zephyr/.config`, then run `west rig-logs rtt -d <build-dir> -r <runner> --dev-id <probe-id> --duration 15 --json`. This uses `west rtt`, which the `jlink`, `pyocd`, and `openocd` runners support. Without `-d`, rig-logs uses SEGGER's JLinkRTTLogger with `--device` and `--probe`.
   - Without `--duration` or `--lines`, rig-logs streams until interrupted.
6. Compare the output with the expected observation. If there is no output, check the baud rate, that the console or RTT backend is enabled in `zephyr/.config`, and the chosen node in `zephyr.dts`, then use the troubleshoot skill. Ask the user to describe anything only a person can see, such as LEDs.
7. Report using the format in `project/.kit/WORKFLOW.md`, with the runner, the flash command, the probe ID, and the key log lines.
