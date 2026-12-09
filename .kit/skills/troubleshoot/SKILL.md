---
name: troubleshoot
description: Explain or diagnose nRF Connect SDK behavior using project sources, generated artifacts, exact SDK revisions, and hardware evidence. Use for build or link errors, Kconfig warnings, "my config option has no effect", a peripheral or node that is missing, a device that is silent on UART or RTT, crashes and fault logs, unexpected current draw, or questions about how an SDK feature works.
---

# Understand and troubleshoot

Run rig commands with `--json` and read the result from stdout; build output goes to stderr.

1. Identify the variant, board, and symptom or question. Run `west rig-doctor --json` and inspect the selected build directory if the result could depend on the toolchain, local SDK, or CMake cache. Pass `-d <build-dir>` to check one build.
2. Follow the code path from `project/` into the workspace's SDK. `west rig-build` writes to `build/<board>/<variant>/`. With sysbuild, the application image is in its `project/` subdirectory and other images sit beside it. In the image directory, check the compiled sources and include paths in `compile_commands.json`, the generated devicetree in `zephyr/zephyr.dts`, and the effective Kconfig in `zephyr/.config`.
3. Gather the relevant evidence. For a hardware symptom, identify the device and runner, and capture output with `west rig-logs uart` or `west rig-logs rtt` using `--duration` or `--lines`; without a limit it streams until interrupted. Record firmware revision, test conditions, and measurement settings. For power or timing tests, detach the debugger.
4. Form a hypothesis, make the smallest relevant change, and repeat the same check. Link the source, generated files, logs, and Git diff in the result. State which behavior was observed and which remains to be verified.
