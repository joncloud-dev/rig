---
name: first-build
description: Turn a firmware idea or feature request into the first verified nRF Connect SDK build for the user's board.
---

# From idea to first build

1. Establish the board, application goal, and one observable behavior. Use the board's full west target including qualifiers. Inspect local board definitions for the hardware revision, supported runners, and pin assignments.
2. Find a relevant example, driver, binding, or Kconfig definition in the workspace SDK. Use the smallest application change that demonstrates the requested behavior.
3. Keep source and build settings under `project/`. Name reusable configurations in `sample.yaml` and declare the full target in `platform_allow`. Give reusable Kconfig and devicetree changes separate files under `config/` and `boards/`.
4. Build with `west rig-build <variant>`. Check generated devicetree and Kconfig for the intended features. Run `west rig-check` where the project defines variants.
5. Record the variant, board, command, result, and relevant source or build files. If the user is testing on hardware, name the expected observation and report what the hardware actually showed.
