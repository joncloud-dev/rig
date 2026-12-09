---
name: update-sdk
description: Move a rig project to a different nRF Connect SDK release or revision without losing local SDK edits. Use for "update to NCS v3.5", "pin a fix from sdk-nrf main", "which SDK version am I on", or after changing project/west.yml.
---

# Update the SDK

A rig workspace is tied to one SDK seed release and its toolchain, recorded in `project/kit.lock`. A different release tag needs a fresh workspace. A revision within the same release can be updated in place.

1. Record the current state. Run `west rig-doctor --json --no-hardware` for the seed release, toolchain, and `sdk_revisions`. Run `west diff` to find local edits in `nrf/`, `zephyr/`, and `modules/`. The first run in a new workspace can take several minutes while Git refreshes its file index, so run it in the background or with a long timeout.
2. Preserve every SDK edit before anything else. In each changed repository, commit the edit on a named branch, or save it with `git -C <repo> diff > project/patches/<repo>.patch`. Tell the user which edits were found and where they were saved.
3. Read the release notes and migration guide for the target release in `nrf/doc/nrf/releases_and_maturity/` once it is available. Before then, search them with Nordic MCP if your client has it, or ask the user for them. List the changes that affect this project's boards, Kconfig symbols, and APIs.
4. For a revision within the same release, such as a commit or branch that fixes a bug, edit `revision` in `project/west.yml` and run `west update --fetch=smart`. Rig keeps the current toolchain.
5. For a different release tag, ask the user before creating a new workspace. Copy `project/` into a new workspace directory without `kit.lock`, set the new tag in its `west.yml`, and run `./project/rig init` there. Reapply the saved SDK edits in the new workspace and resolve any conflicts. Keep the old workspace until the new one passes.
6. Run `west rig-check --json`, then fix deprecated or renamed symbols and APIs with the troubleshoot skill. Report using the format in `project/.kit/WORKFLOW.md`, including the old and new revisions and every reapplied SDK edit.
