"""Validate, stage and publish an independent SDK workspace."""

import configparser
import ctypes
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from west.manifest import ImportFlag, Manifest, ManifestImportFailed, MalformedManifest

MANIFEST_REV = "refs/heads/manifest-rev"

os.environ.pop("WEST_CONFIG_LOCAL", None)
os.environ.update(WEST_CONFIG_SYSTEM=os.devnull, WEST_CONFIG_GLOBAL=os.devnull,
                  GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")


def command(argv, cwd, *, capture=False, check=True, preview=True):
    if preview:
        print(f"+ {shlex.join(argv)} (in {cwd})", file=sys.stderr, flush=True)
    return subprocess.run(
        argv, cwd=cwd, stdin=subprocess.DEVNULL, text=True,
        capture_output=capture, check=check,
    )


def git(repo, *args):
    result = command(["git", *args], repo, capture=True, check=False, preview=False)
    if result.returncode:
        raise ValueError(f"{repo}: git {shlex.join(args)}: {result.stderr.strip()}")
    return result.stdout.strip()


def own_metadata(repo, top):
    git_dir = Path(git(repo, "rev-parse", "--absolute-git-dir")).resolve()
    if not git_dir.is_relative_to(top / ".git"):
        raise ValueError(f"{repo} uses Git metadata outside {top}/.git.")
    if (git_dir / "commondir").exists() or (git_dir / "objects/info/alternates").exists():
        raise ValueError(f"{repo} uses shared Git metadata. Use an independent checkout.")
    if (git_dir / "objects").is_symlink() or (git_dir / "refs").is_symlink():
        raise ValueError(f"{repo} uses symlinked Git objects or refs.")
    worktree = command(["git", "config", "--local", "--get", "core.worktree"], repo,
                       capture=True, check=False, preview=False).stdout.strip()
    if worktree and Path(worktree).is_absolute():
        raise ValueError(f"{repo} uses an absolute Git worktree path.")
    marker = repo / ".git"
    if marker.is_file():
        pointer = marker.read_text().strip().removeprefix("gitdir: ")
        if Path(pointer).is_absolute():
            raise ValueError(f"{repo} uses an absolute Git metadata path.")
    if git(repo, "rev-parse", "--show-toplevel") != str(repo):
        raise ValueError(f"{repo} is not the root of its own checkout.")


def verify_repo(repo, expected, submodules):
    if not (repo / ".git").is_dir() or (repo / ".git").is_symlink():
        raise ValueError(f"{repo} must have an independent .git directory.")
    own_metadata(repo, repo)
    head = git(repo, "rev-parse", "HEAD")
    resolved = git(repo, "rev-parse", "--verify", f"{expected}^{{commit}}")
    if head != resolved:
        raise ValueError(f"{repo} is at {head}. Expected {expected} ({resolved}).")
    status = git(repo, "status", "--porcelain=v1", "--untracked-files=all",
                 "--ignore-submodules=none")
    if status:
        raise ValueError(f"{repo} has local changes:\n{status}")
    verify_submodules(repo, submodules)
    return head


def verify_submodules(repo, submodules, *, check_dirty=True):
    required = {sm.path for sm in submodules} if isinstance(submodules, list) else set()
    if not (repo / ".gitmodules").is_file() and not required:
        return
    raw_status = command(["git", "submodule", "status", "--recursive"], repo,
                         capture=True, preview=False).stdout
    seen = set()
    for line in raw_status.splitlines():
        state = line[0]
        _, path = line[1:].split(" ", 1)
        path = path.rsplit(" (", 1)[0]
        seen.add(path)
        if state == "-" and not submodules:
            continue
        if state == "-" and isinstance(submodules, list) and path not in required:
            if not any(path.startswith(parent + "/") for parent in required):
                continue
        if state != " ":
            raise ValueError(f"{repo / path}: submodule status is {line.strip()}.")
        child = (repo / path).resolve()
        if not child.is_relative_to(repo):
            raise ValueError(f"{repo / path}: submodule escapes the checkout.")
        own_metadata(child, repo)
        if check_dirty:
            dirty = git(child, "status", "--porcelain=v1", "--untracked-files=all",
                        "--ignore-submodules=none")
            if dirty:
                raise ValueError(f"{child} has local changes:\n{dirty}")
    if required - seen:
        raise ValueError(f"{repo}: missing submodules {', '.join(sorted(required - seen))}.")


def verify_seed(seed, release):
    if (seed / ".west").is_symlink() or (seed / ".west/config").is_symlink():
        raise ValueError(f"{seed}: .west/config must be inside the seed without symlinks.")
    manifest = Manifest.from_topdir(seed)
    sdk = manifest.projects[0]
    if sdk.path != "nrf":
        raise ValueError(f"{seed}: expected the seed manifest repository at nrf/.")
    print(f"Verifying SDK seed at {seed}", flush=True)

    def verify_project(project):
        repo = seed / project.path
        if repo.resolve() != repo or not repo.is_relative_to(seed):
            raise ValueError(f"{repo}: repository path escapes the seed or contains a symlink.")
        if project is not sdk and not manifest.is_active(project) and not (repo / ".git").exists():
            return None
        expected = f"refs/tags/{release}" if project is sdk else project.revision
        head = verify_repo(repo, expected, project.submodules)
        if project is not sdk and command(
                ["git", "show-ref", "--verify", "--quiet", MANIFEST_REV],
                repo, check=False, preview=False).returncode == 0:
            imported = git(repo, "rev-parse", "--verify", MANIFEST_REV)
            if imported != head:
                raise ValueError(f"{repo}: manifest-rev is {imported}, expected {head}.")
        return project.path, head

    verified = {}
    errors = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        # The per-project porcelain checks below cover every included repository.
        # Use the original west manifest for the SDK repository's diagnostics.
        diagnostics = [pool.submit(command, ["west", action, sdk.path], seed,
                                   capture=True, check=False)
                       for action in ("status", "diff")]
        futures = [pool.submit(verify_project, project) for project in manifest.projects]
        for future in futures:
            try:
                if result := future.result():
                    verified[result[0]] = result[1]
            except (ValueError, subprocess.CalledProcessError) as error:
                errors.append(str(error))
        for diagnostic in diagnostics:
            result = diagnostic.result()
            if result.returncode and not errors:
                errors.append(result.stderr.strip() or f"{shlex.join(result.args)} failed")
    if errors:
        raise ValueError("SDK seed failed verification:\n" + "\n".join(errors))
    return verified


def reconcile_exact(stage, seed_revisions):
    """Resolve pinned imports against the verified copies before changing any refs."""
    commits = {}

    def exact_commit(project):
        repo = stage / project.path
        expected = seed_revisions.get(project.path)
        metadata = repo / ".git"
        if (not expected or not metadata.is_dir() or metadata.is_symlink()
                or git(repo, "rev-parse", "--verify", "HEAD") != expected):
            raise ValueError(f"{project.path} has no verified checkout at the expected commit")
        revision = project.revision
        if not re.fullmatch(r"(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})", revision):
            ref = git(repo, "rev-parse", "--verify", "--symbolic-full-name",
                      "--end-of-options", revision)
            if not ref.startswith("refs/tags/"):
                raise ValueError(f"{project.path} uses revision {revision!r}, which needs west update")
        resolved = git(repo, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
        if resolved != expected:
            raise ValueError(f"{project.path} needs {revision} ({resolved})")
        commits[project.path] = resolved
        return resolved

    def import_at_pin(project, path):
        commit = exact_commit(project)
        kind = git(stage / project.path, "cat-file", "-t", f"{commit}:{path}")
        if kind == "blob":
            return project.read_at(path, rev=commit).decode(Manifest.encoding)
        if kind == "tree":
            return [
                project.read_at(PurePosixPath(path) / name, rev=commit).decode(Manifest.encoding)
                for name in project.listdir_at(path, rev=commit)
                if Path(name).suffix in (".yml", ".yaml")
            ]
        raise ManifestImportFailed(project, path)

    try:
        manifest = Manifest.from_topdir(stage, importer=import_at_pin,
                                        import_flags=ImportFlag.FORCE_PROJECTS)
        active = [project for project in manifest.projects[1:] if manifest.is_active(project)]
        for project in active:
            exact_commit(project)
            # The seed was checked for edits before copying. Check the target
            # manifest's submodule requirements without rescanning file contents.
            verify_submodules(stage / project.path, project.submodules, check_dirty=False)
    except (ValueError, ManifestImportFailed, subprocess.CalledProcessError) as error:
        print(f"Using west update to reconcile the project manifest: {error}", flush=True)
        return False

    # West's normal import resolution reads manifest-rev. Establish it in the
    # copies and leave HEAD detached at the same commit without a checkout.
    for path, commit in commits.items():
        repo = stage / path
        git(repo, "update-ref", "--no-deref", MANIFEST_REV, commit)
        git(repo, "update-ref", "--no-deref", "HEAD", commit)
    print(f"Reused {len(active)} verified SDK checkouts without checkout", flush=True)
    return True


def copy_item(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        # macOS cp -c silently falls back across volumes and on filesystems
        # without clones. Probe a file on the same source and target first.
        clonefile = ctypes.CDLL(None).clonefile
        sample = source / "config" if source.name == ".west" else source / ".git/HEAD"
        probe = dest.with_name(dest.name + ".rig-clone-probe")
        if clonefile(os.fsencode(sample), os.fsencode(probe), 0) == 0:
            probe.unlink()
            command(["cp", "-cRp", str(source), str(dest)], dest.parent, preview=False)
            return "clone"
    else:
        result = command(["cp", "-a", "--reflink=always", str(source), str(dest)], dest.parent,
                         capture=True, check=False, preview=False)
        if result.returncode == 0:
            return "reflink"
        if dest.exists():
            shutil.rmtree(dest)
    command(["cp", "-Rp", str(source), str(dest)], dest.parent, preview=False)
    return "regular"


def stage_workspace(root, state, stage, opts):
    seed = Path(opts["seed_path"])
    started = time.monotonic()
    if opts["offline"]:
        os.environ["GIT_ALLOW_PROTOCOL"] = ""
    revisions = verify_seed(seed, opts["seed_release"])
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir()
    copy_modes = set()
    copy_started = time.monotonic()
    repos = [path for path in revisions
             if not any(str(parent) in revisions for parent in Path(path).parents)]
    for path in [".west", *repos]:
        copy_modes.add(copy_item(seed / path, stage / path))
    copy_seconds = round(time.monotonic() - copy_started, 2)
    print(f"SDK copy via {' and '.join(sorted(copy_modes))} in {copy_seconds:g}s", flush=True)

    (stage / "project").mkdir()
    staged_manifest = stage / "project/west.yml"
    shutil.copy2(root / "project/west.yml", staged_manifest)
    if hashlib.sha256(staged_manifest.read_bytes()).hexdigest() != opts["manifest_sha256"]:
        raise ValueError("project/west.yml changed during init. Rerun init with the updated manifest.")
    command(["west", "config", "--local", "manifest.path", "project"], stage)
    config = configparser.ConfigParser(interpolation=None)
    config.read(stage / ".west/config")
    # A seed can contain user-specific settings and filters. The project
    # manifest supplies the defaults for a newly seeded workspace.
    for key in list(config["manifest"]):
        if key != "path":
            config.remove_option("manifest", key)
    config.set("manifest", "file", "west.yml")
    if not config.has_section("zephyr"):
        config.add_section("zephyr")
    config.set("zephyr", "base", "zephyr")
    config["build"] = {"cmake-args":
                       "-DCMAKE_FIND_USE_PACKAGE_REGISTRY=FALSE -DCMAKE_EXPORT_COMPILE_COMMANDS=ON"}
    with (stage / ".west/config").open("w") as stream:
        config.write(stream)
    exact = reconcile_exact(stage, revisions)
    if not exact:
        command(["west", "update", "--fetch=smart"], stage)
    manifest = Manifest.from_topdir(stage)
    active = [project for project in manifest.projects[1:] if manifest.is_active(project)]
    resolved = {p.name: git(stage / p.path, "rev-parse", "HEAD") for p in active}
    if not (stage / "zephyr/share/zephyr-package/cmake").is_dir():
        raise ValueError("The project manifest did not resolve a usable Zephyr checkout.")
    lock = {key: value for key, value in opts.items() if key != "offline"}
    lock["repositories"] = {p.name: p.path for p in active}
    lock["initial_revisions"] = resolved
    lock["seed_revisions"] = revisions
    lock["reconciliation"] = "exact-match" if exact else "west-update"
    lock["copy_modes"] = sorted(copy_modes)
    lock["copy_seconds"] = copy_seconds
    lock["setup_seconds"] = round(time.monotonic() - started, 2)
    (stage / "project/kit.lock").write_text(json.dumps(lock, indent=2) + "\n")

    names = sorted(path.name for path in stage.iterdir() if path.name not in (".west", "project"))
    names.append(".west")  # Publish west configuration after the repositories.
    for name in names:
        if os.path.lexists(root / name):
            raise ValueError(f"{root / name} already exists. Move it aside or use a fresh workspace.")
    tmp = state / "publish.tmp"
    tmp.write_text(json.dumps({"names": names, "manifest_sha256": opts["manifest_sha256"]}))
    tmp.replace(state / "publish.json")


def publish(root, state, stage, opts):
    journal = state / "publish.json"
    transaction = json.loads(journal.read_text())
    digest = hashlib.sha256((root / "project/west.yml").read_bytes()).hexdigest()
    if transaction["manifest_sha256"] != digest or digest != opts["manifest_sha256"]:
        raise ValueError("Restore project/west.yml from the interrupted init, then rerun init.")
    for name in transaction["names"]:
        source, dest = stage / name, root / name
        if source.exists() and not os.path.lexists(dest):
            source.rename(dest)
        elif source.exists() or not dest.exists():
            raise ValueError(f"Cannot resume publishing {name}: check {source} and {dest}.")
    staged_lock = stage / "project/kit.lock"
    final_lock = root / "project/kit.lock"
    if staged_lock.is_file():
        staged_lock.replace(final_lock)
    elif not final_lock.is_file():
        raise ValueError("The interrupted workspace is missing kit.lock. Initialize a fresh workspace.")
    journal.unlink()


def agent_files(root):
    instructions = (
        "Read [the shared Firmware Workspace instructions](project/.kit/WORKFLOW.md).\n"
    )
    for name in ["AGENTS.md", "CLAUDE.md"]:
        path = root / name
        if not os.path.lexists(path):
            path.write_text(instructions)
    for client in [".agents", ".claude"]:
        skills = root / client / "skills"
        if not skills.resolve().is_relative_to(root):
            continue
        skills.mkdir(parents=True, exist_ok=True)
        for source in (root / "project/.kit/skills").iterdir():
            target = skills / source.name
            if not os.path.lexists(target):
                target.symlink_to(os.path.relpath(source, skills), target_is_directory=True)


def main(root):
    state = root / ".rig"
    stage = state / "stage"
    opts = json.loads((state / "setup.json").read_text())
    if not (state / "publish.json").exists():
        stage_workspace(root, state, stage, opts)
    agent_files(root)
    publish(root, state, stage, opts)
    shutil.rmtree(stage)
    (state / "setup.json").unlink()


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except (ValueError, OSError, subprocess.CalledProcessError,
            ManifestImportFailed, MalformedManifest) as error:
        print(f"rig init: {error}", file=sys.stderr)
        sys.exit(1)
