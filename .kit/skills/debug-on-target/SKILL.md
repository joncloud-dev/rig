---
name: debug-on-target
description: Inspect running firmware with a debugger through any west runner, without an interactive GDB session. Use for a crash, fault, hang, or assert on hardware, "where is it stuck", "read this variable or register", setting a breakpoint, or attaching to a device without reflashing.
---

# Debug on target

Follow the hardware rules in `project/.kit/WORKFLOW.md`. Select the probe and runner as in the flash-and-observe skill. Halting the CPU changes timing and can drop radio connections, so say when a step halts the device.

1. Preserve the evidence first. Save the fault log, and resolve its PC and LR with `arm-zephyr-eabi-addr2line -e <image-dir>/zephyr/zephyr.elf <address>` before touching the device.
2. Pick the ELF that matches the firmware on the core you are debugging. With sysbuild, each image has its own `zephyr/zephyr.elf` under the build directory. Stop if you cannot tell which firmware is running.
3. Start a GDB server in the background with `west debugserver -d <build-dir> --no-rebuild -r <runner> --dev-id <probe-id>`. The default GDB ports are 2331 for `jlink`, 3333 for `pyocd` and `openocd`, and 1337 for `probe-rs`; `--gdb-port` changes it. `west debugserver` does not flash the device, but connecting usually halts the CPU. `west debug` flashes before it starts, so use `debugserver` to inspect firmware that is already running.
4. Run GDB in batch mode so each step returns: `arm-zephyr-eabi-gdb -batch <elf> -ex "target extended-remote :<port>" -ex "info threads" -ex "bt" -ex "info registers"`. Add `-ex "break <function>" -ex "continue"` or `-ex "print <variable>"` as needed, with a timeout around the command. Stop the GDB server when you finish.
5. If variables are optimized out, propose a debug build with `CONFIG_DEBUG_OPTIMIZATIONS=y` and `CONFIG_DEBUG_THREAD_INFO=y` in a separate variant. Diagnose the original build first, because the change alters timing and stack use.
6. Report using the format in `project/.kit/WORKFLOW.md`, with the runner, the ELF, the GDB commands, and the backtrace or values found.
