# Firmware Workspace

An unofficial community prototype for nRF Connect SDK (NCS). Start with an editable local SDK and a native toolchain, then add your firmware under `project/`.

## Start a workspace

On Apple Silicon macOS, install Git, Python 3.9 or newer, and nRF Util. Install the SDK Manager command with `nrfutil install sdk-manager`. [nRF Util downloads](https://www.nordicsemi.com/Products/Development-tools/nRF-Util)

Clone or copy this template into `project/` under a new workspace directory, then run these commands from the workspace root.

```sh
./project/rig init
./project/rig shell
```

`rig init` uses SDK Manager to locate or install NCS v3.4.0 and its toolchain. Rig checks the seed's Git revisions and worktrees before copying, then resolves `project/west.yml` against the copies. When all pins and required submodules match, rig sets the west refs without running checkout. It uses `west update --fetch=smart` when the seed needs revision changes or the manifest uses moving refs. On APFS, rig attempts to clone the files using copy-on-write. Budget several GB for a full copy on filesystems that need one.

For a preinstalled SDK in another location, use `./project/rig init --seed /path/to/sdk`. Add `--offline` to require an installed seed and prevent Git fetches during setup. Use `--toolchain-path` to select an already installed SDK Manager bundle by path. Use `--seed-release` if the project's manifest pins a revision different from the installed seed tag. Moving to a different manifest can require a fetch. Preserve SDK edits before running `west update` in the rig shell.

The shell starts at the workspace root with the toolchain and workspace Zephyr paths exported. Start `codex` or `claude` there, or run a single command from outside the shell with `./project/rig shell -- west rig-doctor`. Generated setup state lives in `.rig/` and `project/kit.lock`. Edit the project's manifest to change its SDK dependency. The lock records the SDK seed, toolchain, and initially resolved revisions on this machine.

Nordic MCP is optional. It lets agents search Nordic documentation beyond the workspace, such as release notes, product specifications, and known issues, using a myNordic sign-in. In Claude Code, add it with `claude mcp add --transport http nordic-mcp https://aidev.nordicsemi.com/mcp` and run `/mcp` in a session to sign in. `west rig-doctor` reports which client configs include it. [Nordic MCP setup for other clients](https://docs.nordicsemi.com/r/bundle/nordic-mcp/page/user_guide.html)

## Build firmware

For an existing app under `project/`, run `west build -b <board> -d build/manual project`. For a named build, add an entry to the app's Twister-format `project/sample.yaml`.

```yaml
tests:
  app.myboard.debug:
    platform_allow: [myboard/soc]
```

Use the actual board target and qualifiers in `platform_allow`. List variants with `west rig-build`. Build one with `west rig-build debug`, specifying `--board` if the variant has multiple targets. Run `west rig-check` to build the declared variants with Twister. Flash a particular output with `west flash -d <build-dir>`.

For a direct CMake build from the rig shell, run `cmake -S project -B build/direct -G Ninja -DBOARD=<board> -DCMAKE_FIND_USE_PACKAGE_REGISTRY=FALSE -DCMAKE_EXPORT_COMPILE_COMMANDS=ON` followed by `cmake --build build/direct`. Check the SDK paths with `west rig-doctor -d build/direct`.

```sh
west rig-doctor
west rig-logs uart --port /dev/cu.usbmodem123 --baud 115200
west rig-logs rtt -d <build-dir> -r <runner> --dev-id <probe-id>
```

Flash and debug with any west runner the board supports, such as `jlink`, `nrfutil`, `pyocd`, `openocd`, or `probe-rs`. `west rig-doctor` lists probes from nrfutil, pyOCD, and probe-rs when they are installed. `rig-logs rtt -d` reads RTT through `west rtt` with the `jlink`, `pyocd`, or `openocd` runner; `--device` and `--probe` use SEGGER's JLinkRTTLogger instead. `rig-logs` streams until interrupted; add `--duration <seconds>` or `--lines <n>` to stop on its own. The four west extensions support `--json`.
