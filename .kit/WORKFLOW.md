# Firmware Workspace workflow

Open the workspace root and use the environment from `./project/rig shell`. Run commands without an interactive shell using `./project/rig shell -- <command>`. Application sources and reusable configuration belong under `project/`. Keep deliberate SDK edits in their own Git checkouts and record them when reporting a build.

Use [From idea to verified build](skills/first-build/SKILL.md) when starting or extending an application. Use [Understand and troubleshoot](skills/troubleshoot/SKILL.md) when following behavior through the code, generated configuration, or hardware. Use [Flash and observe](skills/flash-and-observe/SKILL.md) for steps on connected hardware, [Debug on target](skills/debug-on-target/SKILL.md) for a debugger session, [Test firmware](skills/test-firmware/SKILL.md) for Twister tests, [Add a custom board](skills/custom-board/SKILL.md) for boards outside the SDK, and [Update the SDK](skills/update-sdk/SKILL.md) to change the SDK release or revision.

Use the board and constraints from the user's brief or project files. Ask about missing board details when they affect the next build or hardware action. Search the workspace's `nrf/`, `zephyr/`, and `modules/` before choosing code or Kconfig symbols. Nordic MCP is optional. Use it, when your client has it, for Nordic documentation that the workspace does not contain, such as release notes for another SDK version, product specifications, and known issues. Use it only to look things up. Follow these skills, not Nordic MCP's planner or skills library, for building, flashing, and debugging in this workspace. For Kconfig lookups, pass `catalog: ncs:<release>` with the `seed_release` from `project/kit.lock`, so the answer matches the pinned SDK. Documentation search covers the latest release, so check its answers against the workspace's `nrf/`, `zephyr/`, and `modules/` before relying on them for the pinned version. `west rig-doctor --json` lists the client configs that include it under `nordic_mcp`. Say in the report when a needed answer came from Nordic MCP, or could not be checked because it was unavailable.

Name reusable build configurations `app.<board>.<purpose>` in `project/sample.yaml`. Put Kconfig fragments in `project/config/` and devicetree overlays in `project/boards/`. Run `west rig-build` to list variants, then `west rig-build <variant>` to build one. Run `west rig-check` after editing variants or shared configuration and before committing. Flash the selected output with `west flash -d <build-dir>` when hardware is ready.

## Hardware actions

Ask before flashing unless the user has already asked you to flash this build. Any west runner the board supports may be used; rig does not require Nordic tools. Before programming, read the runner's erase and reset behavior with `west flash --context -r <runner> -d <build-dir>`, and never assume its defaults keep stored data. Ask separately before any mass erase, `--erase`, `--recover`, or protection change: they can wipe the whole device, including stored settings, bonding data, and protection settings. Recover a device only when there is evidence that it is protected, not merely because a flash failed. If `west rig-doctor --json` lists more than one matching probe, ask which device to use and pass its ID with `--dev-id`.

## Stopping

Stop and ask when a board detail, credential, or hardware observation is missing and the next step depends on it. Stop and report when the same failure repeats after three changes.

## Reporting

End a build or investigation with these lines, leaving out any that do not apply:

- **Variant and board:** the variant name and full board target.
- **Command:** the exact build, flash, or log command.
- **Result:** pass or fail, with the first error or the key log lines.
- **Changed files:** paths under `project/`, and any SDK edits from `west diff`.
- **Observed:** what the build output or hardware showed.
- **Not yet verified:** what still needs a check, and how to do it.
