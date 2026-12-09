"""West commands shared by humans and coding agents."""

import fcntl
import hashlib
import json
import os
import platform
import re
import shlex
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import yaml
from west.commands import WestCommand


def preview(argv):
    print("+ " + shlex.join(map(str, argv)), file=sys.stderr, flush=True)


def run(argv, root, structured=False):
    preview(argv)
    return subprocess.run(argv, cwd=root, stdin=subprocess.DEVNULL,
                          stdout=sys.stderr if structured else None).returncode


def emit(result, structured):
    if structured:
        print(json.dumps(result), flush=True)
    else:
        print(yaml.safe_dump(result, sort_keys=False).rstrip(), flush=True)


@contextmanager
def build_lock(path, directory):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            raise ValueError(f"{directory} is busy with build process {lock.read().strip()}.") from None
        lock.seek(0)
        lock.truncate()
        lock.write(f"{os.getpid()}\n")
        lock.flush()
        yield


def variants(root):
    path = root / "project/sample.yaml"
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a Twister sample mapping.")
    common = data.get("common") or {}
    tests = data.get("tests") or {}
    if not isinstance(common, dict) or not isinstance(tests, dict):
        raise ValueError(f"{path}: expected common and tests mappings.")
    result = {}
    for name, settings in tests.items():
        if not isinstance(name, str) or not re.fullmatch(r"app\.[\w-]+\.[\w.-]+", name):
            raise ValueError(f"{path}: use an app.<board>.<purpose> ID for {name!r}.")
        settings = settings or {}
        if not isinstance(settings, dict):
            raise ValueError(f"{path}: expected test settings for {name}.")
        boards = settings.get("platform_allow", common.get("platform_allow", []))
        if isinstance(boards, str):
            boards = boards.split()
        if not isinstance(boards, list) or any(not valid_board(value) for value in boards):
            raise ValueError(f"{path}: invalid platform_allow for {name}.")
        result[name] = boards
    return result


def config_digest(root):
    """Hash sample.yaml and the names of files CMake only discovers at configure time.

    CMake tracks edits to overlays and fragments it already found, but not new,
    renamed, or deleted ones, so a change to this set needs a pristine build.
    """
    project = root / "project"
    digest = hashlib.sha256((project / "sample.yaml").read_bytes())
    names = set()
    for pattern in ("*.conf", "*.overlay", "boards/**/*", "config/**/*", "sysbuild/**/*"):
        names.update(path.relative_to(project).as_posix()
                     for path in project.glob(pattern) if path.is_file())
    for name in sorted(names):
        digest.update(b"\0" + name.encode())
    return digest.hexdigest()


def valid_board(board):
    return isinstance(board, str) and bool(re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", board)) and all(
        part not in (".", "..") for part in board.split("/")
    )


def select_variant(menu, request):
    if request in menu:
        return request
    hits = [name for name in menu if name.rsplit(".", 1)[-1] == request]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(f"Variant {request!r} is ambiguous. Choose from {', '.join(hits)}.")
    raise ValueError(f"Unknown variant {request!r}. Run west rig-build to list variants.")


def expected_paths(root):
    zephyr = (root / "zephyr").resolve()
    return {"ZEPHYR_BASE": zephyr, "Zephyr_DIR": zephyr / "share/zephyr-package/cmake"}


def validate_environment(root):
    for key, path in expected_paths(root).items():
        value = os.environ.get(key)
        if not value or Path(value).resolve() != path:
            raise ValueError(f"{key} must resolve to {path}. Open ./project/rig shell.")


def cache_report(directory, root):
    expected = expected_paths(root)
    caches = []
    for filename in sorted(directory.rglob("CMakeCache.txt")):
        paths = {}
        for line in filename.read_text(errors="replace").splitlines():
            key = line.split(":", 1)[0]
            if key in expected and "=" in line:
                paths[key] = line.split("=", 1)[1]
        if paths:
            mismatched = [key for key, value in paths.items()
                          if not Path(value).is_absolute() or Path(value).resolve() != expected[key]]
            caches.append({"cache": str(filename.relative_to(root)), "paths": paths,
                           "mismatched": mismatched})
    return caches


def show_mismatches(caches):
    mismatches = [entry["cache"] for entry in caches if entry["mismatched"]]
    if mismatches:
        print("SDK mismatch in " + ", ".join(mismatches) + ". Use a fresh build directory "
              "or move the old directory aside and rerun the original build command.", file=sys.stderr)
    return bool(mismatches)


def serial_ports():
    from serial.tools.list_ports import comports

    return [{"port": port.device, "description": port.description, "serial": port.serial_number,
             "manufacturer": port.manufacturer,
             "vid": None if port.vid is None else f"{port.vid:04x}",
             "pid": None if port.pid is None else f"{port.pid:04x}"}
            for port in sorted(comports())]


def list_tool(argv, root, parse):
    preview(argv)
    try:
        result = subprocess.run(argv, cwd=root, capture_output=True, stdin=subprocess.DEVNULL,
                                text=True, timeout=15, check=True)
        return parse(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        stderr = getattr(error, "stderr", None)
        return {"error": stderr.strip() if stderr else str(error)}


PROBE_RS_LINE = re.compile(r"^\[\d+\]:\s*(?P<name>.*?)\s*\(VID: (?P<vid>\w+), PID: (?P<pid>\w+)"
                           r"(?:, Serial: (?P<serial>[^,)]+))?(?:, (?P<kind>[^)]+))?\)")


def parse_probe_rs(text):
    found = []
    for line in text.splitlines():
        match = PROBE_RS_LINE.match(line.strip())
        if match:
            probe = {key: value for key, value in match.groupdict().items() if value}
            if "serial" in probe:
                probe["dev_id"] = f"{probe['vid']}:{probe['pid']}:{probe['serial']}"
            found.append(probe)
    return found


def probes(root):
    """List debug probes with every probe tool on PATH, so non-Nordic probes show up too."""
    report = {}
    if shutil.which("nrfutil"):
        report["nrfutil"] = list_tool(
            ["nrfutil", "--log-level=off", "--log-output=stdout", "--json", "--skip-overhead",
             "device", "list"], root, lambda text: json.loads(text)["devices"])
    if shutil.which("pyocd"):
        report["pyocd"] = list_tool(
            ["pyocd", "json", "--probes"], root,
            lambda text: [{key: board.get(key) for key in
                           ("unique_id", "vendor_name", "product_name", "board_name", "target")}
                          for board in json.loads(text)["boards"]])
    if shutil.which("probe-rs"):
        report["probe-rs"] = list_tool(["probe-rs", "list"], root, parse_probe_rs)
    return report


NORDIC_MCP_HOST = "aidev.nordicsemi.com/mcp"


def nordic_mcp(root):
    """Find Nordic MCP in the coding clients' config files.

    Sign-in, connectors added in a web account, and servers that an editor
    extension configures at runtime are not visible here.
    """
    home = Path.home()
    found = []

    def text_has(label, path):
        try:
            if NORDIC_MCP_HOST in path.read_text(errors="replace"):
                found.append({"client": label, "config": str(path)})
        except OSError:
            pass

    claude = home / ".claude.json"
    try:
        settings = json.loads(claude.read_text())
        scopes = {"user": settings.get("mcpServers") or {},
                  "local": (settings.get("projects") or {}).get(str(root), {}).get("mcpServers") or {}}
        for scope, servers in scopes.items():
            if NORDIC_MCP_HOST in json.dumps(servers):
                found.append({"client": f"Claude Code ({scope})", "config": str(claude)})
    except (OSError, ValueError, AttributeError):
        pass
    codex = Path(os.environ.get("CODEX_HOME", home / ".codex"))
    code_user = (home / "Library/Application Support/Code/User" if platform.system() == "Darwin"
                 else home / ".config/Code/User")
    for label, path in [
        ("Claude Code (project)", root / ".mcp.json"),
        ("Codex", codex / "config.toml"),
        ("Codex (project)", root / ".codex/config.toml"),
        ("VS Code", code_user / "mcp.json"),
        ("VS Code (workspace)", root / ".vscode/mcp.json"),
        ("Cursor", home / ".cursor/mcp.json"),
        ("Cursor (workspace)", root / ".cursor/mcp.json"),
        ("Windsurf", home / ".codeium/windsurf/mcp_config.json"),
    ]:
        text_has(label, path)
    return {"url": "https://" + NORDIC_MCP_HOST, "configured_in": found,
            "note": "Optional. Sign-in and web or extension-managed connectors are not checked."}


class RigCommand(WestCommand):
    def __init__(self):
        super().__init__(self.command, self.help_text, self.help_text)

    def do_add_parser(self, parser_adder):
        parser = parser_adder.add_parser(self.name, help=self.help, description=self.description)
        parser.add_argument("--json", action="store_true", help="Emit JSON on stdout")
        self.add_arguments(parser)
        return parser

    def do_run(self, args, unknown):
        try:
            code = self.execute(args, Path(self.topdir).resolve())
        except KeyboardInterrupt:
            code = 130
        except (ValueError, OSError, subprocess.SubprocessError, yaml.YAMLError) as error:
            if args.json:
                emit({"error": str(error)}, True)
            print(f"west {self.name}: {error}", file=sys.stderr)
            code = 1
        if code:
            raise SystemExit(code)


class Doctor(RigCommand):
    command = "rig-doctor"
    help_text = "Inspect SDK, toolchain, build caches, and connected hardware"

    def add_arguments(self, parser):
        parser.add_argument("-d", "--build-dir", type=Path, action="append",
                            help="Check an additional build directory inside the workspace")
        parser.add_argument("--no-hardware", action="store_true", help="Skip probe and port enumeration")

    def execute(self, args, root):
        metadata = json.loads((root / "project/kit.lock").read_text())
        expected = expected_paths(root)
        directories = [root / "build", root / "twister-out"]
        for path in args.build_dir or []:
            resolved = (root / path).resolve()
            if not resolved.is_relative_to(root):
                raise ValueError("Build directories must be inside the workspace.")
            directories.append(resolved)
        caches = {}
        for directory in directories:
            caches.update({entry["cache"]: entry for entry in cache_report(directory, root)})
        expected_env = {key: str(path) for key, path in expected.items()}
        actual = {key: os.getenv(key) for key in expected}
        revisions = {}
        for project in self.manifest.projects[1:]:
            if self.manifest.is_active(project):
                revisions[project.name] = project.sha("HEAD") if project.is_cloned() else None
        toolchain_ok = ((Path(metadata["toolchain_path"]) / "bin/python3").is_file()
                        and metadata["host"] == f"{platform.system()}-{platform.machine()}")
        report = {
            "workspace": str(root),
            "registered_manifest": self.config.get("manifest.path"),
            "sdk_revisions": revisions,
            "seed": {"release": metadata["seed_release"], "path": metadata["seed_path"],
                     "available": Path(metadata["seed_path"]).is_dir(),
                     "copy_modes": metadata["copy_modes"]},
            "sdk_manager": metadata["sdk_manager"],
            "toolchain": {"bundle": metadata["toolchain_bundle_id"], "path": metadata["toolchain_path"],
                          "available": toolchain_ok},
            "expected": expected_env, "environment": actual, "caches": list(caches.values()),
            "nordic_mcp": nordic_mcp(root),
        }
        if not args.no_hardware:
            report.update(serial_ports=serial_ports(), probes=probes(root))
        emit(report, args.json)
        mismatch = show_mismatches(caches.values())
        bad_environment = any(not value or Path(value).resolve() != expected[key]
                              for key, value in actual.items())
        if bad_environment or not toolchain_ok:
            print("Toolchain environment mismatch. Run ./project/rig init and reopen the rig shell.",
                  file=sys.stderr)
        return int(mismatch or bad_environment or not toolchain_ok or None in revisions.values())


class Build(RigCommand):
    command = "rig-build"
    help_text = "List or build variants from project/sample.yaml"

    def add_arguments(self, parser):
        parser.add_argument("variant", nargs="?", help="Full variant ID or unique short name")
        parser.add_argument("-b", "--board", help="Select one of the variant's supported boards")

    def execute(self, args, root):
        menu = variants(root)
        if not args.variant:
            if args.json or menu:
                emit(menu, args.json)
            else:
                print("No variants. Add project/sample.yaml when you choose a board.")
            return 0
        name = select_variant(menu, args.variant)
        boards = menu[name]
        board = args.board or (boards[0] if len(boards) == 1 else None)
        if not valid_board(board) or (boards and board not in boards):
            raise ValueError(f"Select a board for {name} with --board. Allowed: {', '.join(boards) or 'any valid board'}.")
        validate_environment(root)
        directory = root / "build" / board / name
        if not directory.resolve().is_relative_to(root):
            raise ValueError("The build directory resolves outside the workspace.")
        directory.mkdir(parents=True, exist_ok=True)
        lock_path = root / ".rig/build-locks" / board / (name + ".lock")
        with build_lock(lock_path, directory):
            summary_path = directory / "rig-summary.json"
            digest = config_digest(root)
            previous = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
            argv = ["west", "build", "-b", board, "-d", str(directory), "-T", f"project/{name}"]
            caches = cache_report(directory, root)
            if caches and previous.get("config_sha256") != digest:
                argv.extend(["-p", "always"])
            argv.append("project")
            code = 1
            if not show_mismatches(caches):
                code = run(argv, root, args.json)
                caches = cache_report(directory, root)
                if code == 0 and (not caches or show_mismatches(caches)):
                    print("Build did not pass Zephyr SDK path validation.", file=sys.stderr)
                    code = 1
            artifacts = sorted(directory.rglob("zephyr.bin")) if code == 0 else []
            summary = {
                "variant": name, "board": board, "build_dir": str(directory.relative_to(root)),
                "exit_code": code, "config_sha256": digest,
                "firmware_bytes": {str(path.relative_to(directory)): path.stat().st_size
                                   for path in artifacts},
            }
            temp = directory / "rig-summary.tmp"
            temp.write_text(json.dumps(summary, indent=2) + "\n")
            temp.replace(summary_path)
        emit(summary, args.json)
        return code


class Check(RigCommand):
    command = "rig-check"
    help_text = "Run Twister in build-only mode"

    def add_arguments(self, parser):
        pass

    def execute(self, args, root):
        menu = variants(root)
        if not menu:
            raise ValueError("No variants. Add project/sample.yaml first.")
        if not all(menu.values()):
            raise ValueError("Each variant needs platform_allow for a repeatable Twister matrix.")
        validate_environment(root)
        outdir = root / "twister-out"
        argv = ["west", "twister", "-T", "project", "--build-only", "--outdir", str(outdir),
                "--extra-args", "CMAKE_FIND_USE_PACKAGE_REGISTRY=FALSE"]
        for board in sorted({board for boards in menu.values() for board in boards}):
            argv.extend(["-p", board])
        for name in menu:
            argv.extend(["-s", name])
        with build_lock(root / ".rig/twister.lock", outdir):
            code = run(argv, root, args.json)
            caches = cache_report(outdir, root)
            if code == 0 and not caches:
                print("Twister did not configure any declared variants.", file=sys.stderr)
                code = 1
            if show_mismatches(caches):
                code = code or 1
        if args.json:
            emit({"exit_code": code, "output_dir": "twister-out"}, True)
        return code


class Logs(RigCommand):
    command = "rig-logs"
    help_text = "Stream UART or RTT output"

    def add_arguments(self, parser):
        parser.add_argument("transport", choices=("uart", "rtt"))
        parser.add_argument("--port", help="UART serial port")
        parser.add_argument("--baud", type=int, default=115200)
        parser.add_argument("-d", "--build-dir", type=Path,
                            help="Read RTT through west rtt with this build's runner")
        parser.add_argument("-r", "--runner", help="West runner for RTT, such as jlink, pyocd, or openocd")
        parser.add_argument("--dev-id", help="Probe identifier passed to the west runner")
        parser.add_argument("--device", help="SEGGER target device name, for JLinkRTTLogger")
        parser.add_argument("--probe", help="SEGGER J-Link serial number, for JLinkRTTLogger")
        parser.add_argument("--channel", type=int, default=0, help="RTT channel")
        parser.add_argument("--speed", type=int, default=4000, help="SWD clock in kHz")
        parser.add_argument("--duration", type=float,
                            help="Stop after this many seconds instead of streaming until interrupted")
        parser.add_argument("--lines", type=int, help="Stop after this many lines")

    def execute(self, args, root):
        if args.duration is not None and args.duration <= 0:
            raise ValueError("--duration must be positive.")
        if args.lines is not None and args.lines <= 0:
            raise ValueError("--lines must be positive.")
        self.count = 0
        self.deadline = None if args.duration is None else time.monotonic() + args.duration
        if args.transport == "uart":
            code = self.uart(args)
        else:
            code = self.rtt(args, root)
        if self.count == 0 and self.done(args):
            print("No output received before the limit.", file=sys.stderr, flush=True)
        return code

    def done(self, args):
        return ((self.deadline is not None and time.monotonic() >= self.deadline)
                or (args.lines is not None and self.count >= args.lines))

    def record(self, args, device, channel, data):
        line = data.decode(errors="replace").rstrip("\r\n")
        self.count += 1
        if args.json:
            emit({"transport": args.transport, "device": device, "channel": channel, "line": line}, True)
        else:
            print(line, flush=True)

    def uart(self, args):
        import serial

        port = args.port
        if not port:
            available = serial_ports()
            if len(available) != 1:
                raise ValueError("Choose a UART with --port. Available: "
                                 + (", ".join(item["port"] for item in available) or "none"))
            port = available[0]["port"]
        if args.baud <= 0:
            raise ValueError("--baud must be positive.")
        print(f"Reading UART {port} at {args.baud} baud", file=sys.stderr, flush=True)
        with serial.Serial(port, args.baud, timeout=0.5) as connection:
            while not self.done(args):
                data = connection.read_until(size=65536)
                if data:
                    self.record(args, port, 0, data)
        return 0

    def west_rtt(self, args, root):
        directory = (root / args.build_dir).resolve()
        if not directory.is_relative_to(root) or not directory.is_dir():
            raise ValueError("--build-dir must be an existing build directory inside the workspace.")
        argv = ["west", "rtt", "-d", str(directory), "--no-rebuild"]
        if args.runner:
            argv += ["-r", args.runner]
        if args.dev_id:
            argv += ["--dev-id", args.dev_id]
        preview(argv)
        # west rtt reads stdin for interactive input; keep it open and unused.
        process = subprocess.Popen(argv, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=sys.stderr, start_new_session=True)
        device = args.dev_id or args.runner or "west-rtt"
        buffer = b""
        try:
            while not self.done(args):
                ready, _, _ = select.select([process.stdout], [], [], 0.2)
                if ready:
                    data = os.read(process.stdout.fileno(), 65536)
                    if not data:
                        break
                    buffer += data
                    while b"\n" in buffer and not self.done(args):
                        line, buffer = buffer.split(b"\n", 1)
                        self.record(args, device, 0, line)
                elif process.poll() is not None:
                    break
            if buffer.strip() and not self.done(args):
                self.record(args, device, 0, buffer)
            if self.done(args):
                return 0
            return process.wait()
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()

    def rtt(self, args, root):
        if args.build_dir:
            if args.device or args.probe:
                raise ValueError("Use --build-dir with --runner and --dev-id, or --device with --probe, not both.")
            return self.west_rtt(args, root)
        if not args.device or not args.probe:
            raise ValueError("Supply --build-dir to read RTT through west rtt, or --device and --probe "
                             "for JLinkRTTLogger. Run west rig-doctor to list probes.")
        if args.channel < 0 or args.speed <= 0:
            raise ValueError("RTT channel must be nonnegative and SWD speed must be positive.")
        logger = shutil.which("JLinkRTTLogger")
        if not logger:
            raise ValueError("Install SEGGER J-Link tools so JLinkRTTLogger is on PATH.")
        with tempfile.TemporaryDirectory(prefix="rig-rtt-") as directory:
            output = Path(directory) / "rtt.log"
            argv = [logger, "-Device", args.device, "-If", "SWD", "-USB", args.probe,
                    "-Speed", str(args.speed), "-RTTChannel", str(args.channel), str(output)]
            preview(argv)
            process = subprocess.Popen(argv, cwd=root, stdin=subprocess.DEVNULL, stdout=sys.stderr)
            try:
                while not output.exists() and process.poll() is None and not self.done(args):
                    time.sleep(0.1)
                if output.exists():
                    with output.open("rb") as stream:
                        while not self.done(args):
                            data = stream.readline(65536)
                            if data:
                                self.record(args, args.probe, args.channel, data)
                            elif process.poll() is not None:
                                break
                            else:
                                time.sleep(0.1)
                if self.done(args):
                    return 0
                return process.wait()
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
