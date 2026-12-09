# Firmware Workspace workflow

Open the workspace root and use the environment from `./project/rig shell`. Run commands without an interactive shell using `./project/rig shell -- <command>`. Application sources and reusable configuration belong under `project/`. Keep deliberate SDK edits in their own Git checkouts and record them when reporting a build.

Use [From idea to first build](skills/first-build/SKILL.md) when starting or extending an application. Use [Understand and troubleshoot](skills/troubleshoot/SKILL.md) when following behavior through the code, generated configuration, or hardware.

Use the board and constraints from the user's brief or project files. Ask about missing board details when they affect the next build or hardware action. Search the workspace's `nrf/`, `zephyr/`, and `modules/` before choosing code or Kconfig symbols. Nordic MCP is optional.

Name reusable build configurations `app.<board>.<purpose>` in `project/sample.yaml`. Put Kconfig fragments in `project/config/` and devicetree overlays in `project/boards/`. Run `west rig-build` to list variants, then `west rig-build <variant>` to build one. Run `west rig-check` after editing variants or shared configuration and before committing. Flash the selected output with `west flash -d <build-dir>` when hardware is ready.
