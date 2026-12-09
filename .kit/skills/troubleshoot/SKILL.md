---
name: troubleshoot
description: Explain or diagnose nRF Connect SDK behavior using project sources, generated artifacts, exact SDK revisions, and hardware evidence.
---

# Understand and troubleshoot

1. Identify the variant, board, and symptom or question. Run `west rig-doctor` and inspect the selected build directory if the result could depend on the toolchain, local SDK, or CMake cache.
2. Follow the code path from `project/` into the workspace's SDK. Check the compiled source list and include paths in `compile_commands.json`, the generated devicetree in `zephyr.dts`, and the effective Kconfig in `.config`. Check the relevant sysbuild image if the application uses several images.
3. Gather the relevant evidence. For a hardware symptom, identify the device and runner, capture UART or RTT output, and record firmware revision, test conditions, and measurement settings. For power or timing tests, detach the debugger.
4. Form a hypothesis, make the smallest relevant change, and repeat the same check. Link the source, generated files, logs, and Git diff in the result. State which behavior was observed and which remains to be verified.
