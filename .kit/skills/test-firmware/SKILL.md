---
name: test-firmware
description: Run Zephyr Twister tests for a rig project, on the host or on connected hardware with any west runner. Use for "run the tests", "add a unit test", "test on the board", coverage, or checking a change beyond a successful build.
---

# Test firmware

Run Twister through `west twister` from the workspace root in the rig shell. Keep tests under `project/tests/`, each with a `testcase.yaml`.

1. Decide whether the request needs host tests, hardware tests, or both. Ask when both fit and the user has not said. Never require hardware for a host-only test.
2. For host tests, run `west twister -p native_sim -T project/tests -O twister-out/tests`. `native_sim` needs a Linux host. On macOS or Windows, use a Linux machine or container for host tests, or test on hardware. Add `--coverage` when the user wants coverage.
3. For hardware tests, select the probe and runner as in the flash-and-observe skill, and confirm with the user before programming the device. Run `west twister --device-testing --device-serial <port> -p <board-target> -T project/tests -O twister-out/hw --west-runner <runner> --west-flash="--dev-id=<probe-id>"`. `--device-serial` takes the console port path, not the probe serial. For several boards, generate a map with `west twister --generate-hardware-map map.yml`, set each device's `platform` and `runner`, and pass `--hardware-map map.yml`.
4. If the project uses sysbuild, check that the testcase sets `sysbuild: true` where it needs several images.
5. Report the test scope, board target or host platform, runner, exit code, and passed, failed, and skipped counts, using the format in `project/.kit/WORKFLOW.md`. A build that passes is not a passing hardware test. Keep the Twister output directory when tests fail.
