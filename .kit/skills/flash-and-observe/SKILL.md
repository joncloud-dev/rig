---
name: flash-and-observe
description: Flash a built nRF Connect SDK variant to connected hardware and check what the device does. Use for "flash it", "run it on my board", "does it work on the DK", "what is the device printing", or any step that needs UART or RTT output from real hardware.
---

# Flash and observe

Run rig commands with `--json` and read the result from stdout; build output goes to stderr. Follow the hardware rules in `project/.kit/WORKFLOW.md`.

1. Name the variant, its build directory, and the observation that would show it works, such as a log line, an LED, or an advertising name. Build first with `west rig-build <variant> --json` if the build is missing or older than the source.
2. Run `west rig-doctor --json`. Match a probe in `probes` to the board, and a port in `serial_ports` to its UART. If no probe is listed, stop and ask the user to connect the board. If several are listed, ask which one to use.
3. Flash with `west flash -d <build-dir> --dev-id <serial>`. If flashing fails because the device is protected, report the error and ask before retrying with `--recover`, which erases the whole device.
4. Capture output with a limit, starting just before or right after the flash: `west rig-logs uart --port <port> --duration 15 --json`, or `west rig-logs rtt --device <device> --probe <serial> --duration 15 --json`. Without `--duration` or `--lines`, rig-logs streams until interrupted. Use RTT when the application logs over RTT or UART pins are not wired to the probe.
5. Compare the output with the expected observation. If there is no output, check the baud rate, that the console is enabled in `zephyr/.config`, and the chosen `zephyr,console` node in `zephyr.dts`, then use the troubleshoot skill. Ask the user to describe anything only a person can see, such as LEDs.
6. Report using the format in `project/.kit/WORKFLOW.md`, with the flash command, the probe serial, and the key log lines.
