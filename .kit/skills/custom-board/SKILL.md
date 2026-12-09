---
name: custom-board
description: Add a custom board or a new revision of one to a rig project, starting from the closest Nordic development kit. Use for "my own PCB", "custom board with nRF52840 / nRF5340 / nRF54L15 / nRF9151", "different pins than the DK", or a board name that west does not recognize.
---

# Add a custom board

1. Collect the SoC and package, the crystals fitted, regulator configuration, debug interface, and pin assignments for console, buttons, LEDs, and each bus. Ask for a schematic or pin table when pins are missing, and do not guess them. Check SoC constraints, such as pins reserved for NFC, the radio, or the debug interface, in the product specification through Nordic MCP when your client has it. When crystals, regulator, or package are unknown, use the safe default: internal RC oscillator for the 32 kHz clock, LDO instead of DC/DC, and the most common package. List each default in the report for the user to confirm.
2. Pick the closest development kit in `nrf/boards/nordic/` or `zephyr/boards/nordic/` that uses the same SoC. Copy its directory to `project/boards/<vendor>/<board>/` and rename the board in every file name, `board.yml`, Kconfig symbol, and devicetree `model` and `compatible`.
3. Edit the devicetree to match the hardware: pin control, enabled peripherals, LEDs and buttons, and flash partitions. Remove nodes for parts the board lacks. Keep the DK's DC/DC and crystal settings only if the board has the same parts.
4. Make the board root visible to both west and Twister. Add `project/zephyr/module.yml` with `build: settings: board_root: .` if it is missing. Verify with `west boards -n <board>`.
5. Add a variant for the board in `project/sample.yaml` with the full target in `platform_allow`, then run `west rig-build <variant> --json` and `west rig-check --json`. Confirm pins and peripherals in the generated `zephyr.dts`.
6. Report using the format in `project/.kit/WORKFLOW.md`. List the pins and settings taken from the user's documentation and any left at the DK defaults for the user to confirm.
