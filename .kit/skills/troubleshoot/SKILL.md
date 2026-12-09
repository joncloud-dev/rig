---
name: troubleshoot
description: Explain or diagnose nRF Connect SDK behavior using project sources, generated artifacts, exact SDK revisions, and hardware evidence. Use for build or link errors, Kconfig warnings, "my config option has no effect", a peripheral or node that is missing, a device that is silent on UART or RTT, crashes and fault logs, unexpected current draw, or questions about how an SDK feature works.
---

# Understand and troubleshoot

Run rig commands with `--json` and read the result from stdout; build output goes to stderr.

1. Identify the variant, board, and symptom or question. Run `west rig-doctor --json` and inspect the selected build directory if the result could depend on the toolchain, local SDK, or CMake cache. Pass `-d <build-dir>` to check one build. If the symptom shows up at build time, reproduce it with `west rig-build <variant> --json` before concluding, and confirm the cause in the build output or generated files.
2. Follow the code path from `project/` into the workspace's SDK. `west rig-build` writes to `build/<board>/<variant>/`. With sysbuild, the application image is in its `project/` subdirectory and other images sit beside it. In the image directory, check the compiled sources and include paths in `compile_commands.json`, the generated devicetree in `zephyr/zephyr.dts`, and the effective Kconfig in `zephyr/.config`.
3. Rule out the common causes that match the symptom:
   - **Kconfig value did not stick.** Search the build output for `was assigned the value` warnings, which name the unmet dependencies. Compare the requested value with `zephyr/.config`.
   - **Overlay or fragment not applied.** The CMake output lists each `Found devicetree overlay` and `Merged configuration` file. Confirm the file name matches the full board target and that the node reads `status = "okay"` in `zephyr.dts`. CMake finds overlays and fragments only when it configures: `west rig-build` rebuilds from scratch when that set of files changes, but a plain `west build` needs `-p` after adding or renaming one.
   - **Wrong image.** Sysbuild options use `SB_CONFIG_` in `sysbuild.conf`. Settings for another image, such as the network core or bootloader, go in `sysbuild/<image>.conf` or `sysbuild/<image>.overlay`, not the application's files.
   - **Board target.** A `/ns` target runs the application in the non-secure domain behind TF-M, and some peripherals and memory are reserved. Multicore SoCs build a separate image per core.
   - **Memory layout.** If the build uses the Partition Manager, check `partitions.yml` in the build directory. Otherwise, check the partitions in `zephyr.dts`.
   - **Crash.** Take the faulting PC from the log and resolve it with `arm-zephyr-eabi-addr2line -e zephyr/zephyr.elf <address>` from the image directory. Use the debug-on-target skill when you need a backtrace or live state.
   - **Known issues.** When the sources do not explain the behavior, search errata and known issues for the SoC and SDK release with Nordic MCP if your client has it. The workspace copy is in `nrf/doc/nrf/releases_and_maturity/known_issues.rst`.
   - **SDK edits.** Run `west diff` to see local changes in `nrf/`, `zephyr/`, and `modules/` that could explain the behavior. The first run in a new workspace can take several minutes.
4. Gather the relevant evidence. For a hardware symptom, identify the device and runner, and capture output with `west rig-logs uart` or `west rig-logs rtt` using `--duration` or `--lines`; without a limit it streams until interrupted. Record firmware revision, test conditions, and measurement settings. For power or timing tests, detach the debugger.
5. Form a hypothesis, make the smallest relevant change, and repeat the same check. Prefer a fix under `project/` to an SDK edit. If the same failure repeats after three changes, or the next step needs an observation you cannot make, stop and report the evidence so far.
6. When the fix is a project change and no hardware is needed, apply it and rebuild to confirm. Report using the format in `project/.kit/WORKFLOW.md`. Link the source, generated files, logs, and Git diff. State which behavior was observed and which remains to be verified.
