"""Git-backed version history for amount-partition database directories."""

from __future__ import annotations

import subprocess
from pathlib import Path

DB_TRACKED_FILES = ("partition", "goals", "periodic", ".gitignore")
GITIGNORE_CONTENTS = "*.tmp\njournal.json\n"
INITIAL_COMMIT_MESSAGE = "Initial empty database"
BASELINE_COMMIT_MESSAGE = "Baseline existing database"
GITIGNORE_COMMIT_MESSAGE = "Update .gitignore"

# Local identity so commits work even without a global git config (e.g. CI).
_LOCAL_USER_NAME = "amount-partition"
_LOCAL_USER_EMAIL = "amount-partition@localhost"


def _run_git(db_dir: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(db_dir), *args],
        check=check,
        capture_output=True,
        text=True,
    )


def is_git_repo(db_dir: Path | str) -> bool:
    """True only if ``db_dir`` itself is a git work-tree root (not merely inside a parent repo)."""
    db_dir = Path(db_dir).resolve()
    result = _run_git(db_dir, "rev-parse", "--show-toplevel", check=False)
    if result.returncode != 0:
        return False
    return Path(result.stdout.strip()).resolve() == db_dir


def has_commits(db_dir: Path | str) -> bool:
    db_dir = Path(db_dir)
    result = _run_git(db_dir, "rev-parse", "--verify", "HEAD", check=False)
    return result.returncode == 0


def _ensure_gitignore(db_dir: Path) -> None:
    """Ensure ``.gitignore`` exists and ignores tmp files + the command journal."""
    gitignore = db_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE_CONTENTS)
        return
    existing = gitignore.read_text()
    lines_to_add = []
    for line in GITIGNORE_CONTENTS.splitlines():
        if line and line not in existing.splitlines():
            lines_to_add.append(line)
    if lines_to_add:
        suffix = "" if existing.endswith("\n") or not existing else "\n"
        gitignore.write_text(existing + suffix + "\n".join(lines_to_add) + "\n")


def restore_tracked_files(db_dir: Path | str) -> None:
    """Restore DB tracked files from ``HEAD`` (discards uncommitted edits to them)."""
    db_dir = Path(db_dir)
    _run_git(db_dir, "checkout", "HEAD", "--", *DB_TRACKED_FILES)


def _ensure_local_identity(db_dir: Path) -> None:
    """Set a local user.name / user.email if missing so commits never fail."""
    name = _run_git(db_dir, "config", "--local", "--get", "user.name", check=False)
    if name.returncode != 0 or not name.stdout.strip():
        _run_git(db_dir, "config", "--local", "user.name", _LOCAL_USER_NAME)

    email = _run_git(db_dir, "config", "--local", "--get", "user.email", check=False)
    if email.returncode != 0 or not email.stdout.strip():
        _run_git(db_dir, "config", "--local", "user.email", _LOCAL_USER_EMAIL)


def _stage_db_files(db_dir: Path) -> None:
    existing = [name for name in DB_TRACKED_FILES if (db_dir / name).exists()]
    if existing:
        _run_git(db_dir, "add", "--", *existing)


def _commit_if_staged(db_dir: Path, message: str) -> bool:
    """Create a commit if the index has staged changes. Returns True if committed."""
    status = _run_git(db_dir, "diff", "--cached", "--quiet", check=False)
    if status.returncode == 0:
        return False
    _run_git(db_dir, "commit", "-m", message)
    return True


def has_uncommitted_db_changes(db_dir: Path | str) -> bool:
    """True if tracked DB files differ from HEAD or are untracked."""
    db_dir = Path(db_dir)
    result = _run_git(
        db_dir, "status", "--porcelain", "--", *DB_TRACKED_FILES, check=False
    )
    return bool(result.stdout.strip())


def _porcelain_paths(porcelain: str) -> list[str]:
    """Parse paths from ``git status --porcelain`` output."""
    paths: list[str] = []
    for line in porcelain.splitlines():
        if len(line) < 4:
            continue
        entry = line[3:]
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1]
        if entry.startswith('"') and entry.endswith('"'):
            entry = entry[1:-1]
        paths.append(entry)
    return paths


def diff_tracked_files(db_dir: Path | str) -> str:
    """Return ``git diff`` (incl. untracked as new) for tracked DB files."""
    db_dir = Path(db_dir)
    result = _run_git(
        db_dir, "diff", "HEAD", "--", *DB_TRACKED_FILES, check=False
    )
    parts: list[str] = []
    if result.stdout:
        parts.append(result.stdout)

    # ``git diff HEAD`` skips untracked files; include them explicitly.
    status = _run_git(
        db_dir, "status", "--porcelain", "--", *DB_TRACKED_FILES, check=False
    )
    for line, path in zip(status.stdout.splitlines(), _porcelain_paths(status.stdout)):
        if not line.startswith("??"):
            continue
        untracked = _run_git(
            db_dir,
            "diff",
            "--no-index",
            "--",
            "/dev/null",
            path,
            check=False,
        )
        if untracked.stdout:
            parts.append(untracked.stdout)
    return "".join(parts)


def commit_gitignore_housekeeping(db_dir: Path | str) -> bool:
    """
    Commit ``.gitignore`` when it differs from HEAD (e.g. newly written).

    Leaves partition/goals/periodic alone. Returns True if a commit was created.
    """
    db_dir = Path(db_dir)
    if not (db_dir / ".gitignore").exists():
        return False
    status = _run_git(
        db_dir, "status", "--porcelain", "--", ".gitignore", check=False
    )
    if not status.stdout.strip():
        return False
    _run_git(db_dir, "add", "--", ".gitignore")
    return _commit_if_staged(db_dir, GITIGNORE_COMMIT_MESSAGE)


def commit_db_files(db_dir: Path | str, message: str) -> bool:
    """Stage tracked DB files and commit. Returns True if a commit was created."""
    db_dir = Path(db_dir)
    _stage_db_files(db_dir)
    return _commit_if_staged(db_dir, message)


def ensure_db_git(db_dir: Path | str, *, initial: bool = False) -> None:
    """
    Ensure ``db_dir`` is a git repo with a baseline commit.

    - If not a repo: ``git init``, write ``.gitignore``, set local identity, commit.
    - If a repo with no commits: stage DB files and create a baseline commit.
    - If a repo with commits: auto-commit ``.gitignore`` housekeeping only;
      never auto-commit partition/goals/periodic working-tree changes.

    ``initial=True`` uses the "Initial empty database" message (for ``create_db``);
    otherwise a non-repo / no-commit path uses the baseline message.
    """
    db_dir = Path(db_dir)
    db_dir.mkdir(parents=True, exist_ok=True)

    newly_initialized = False
    if not is_git_repo(db_dir):
        _run_git(db_dir, "init")
        newly_initialized = True

    _ensure_gitignore(db_dir)
    _ensure_local_identity(db_dir)

    if newly_initialized or not has_commits(db_dir):
        _stage_db_files(db_dir)
        message = INITIAL_COMMIT_MESSAGE if initial else BASELINE_COMMIT_MESSAGE
        # create_db always has files to commit; if somehow empty, skip quietly
        _commit_if_staged(db_dir, message)
    else:
        commit_gitignore_housekeeping(db_dir)
