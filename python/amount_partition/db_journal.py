"""Ephemeral command journal for amount-partition DB directories.

Stores replayable mutations since the last ``record`` commit. Cleared on record;
never committed (gitignored as ``journal.json``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from amount_partition.db_git import (
    commit_db_files,
    commit_gitignore_housekeeping,
    diff_tracked_files,
    has_uncommitted_db_changes,
    is_git_repo,
    restore_tracked_files,
)

JOURNAL_FILENAME = "journal.json"
DEFAULT_RECORD_MESSAGE = "Update budget - Automatic message"


def journal_path(db_dir: Path | str) -> Path:
    return Path(db_dir) / JOURNAL_FILENAME


def format_display(op: str, args: dict[str, Any]) -> str:
    """Build a short human-readable line, e.g. ``spend vacation 100``."""
    parts: list[str] = [op]
    for key, value in args.items():
        if value is None:
            continue
        if key == "data":
            parts.append("(json)")
            continue
        if isinstance(value, bool):
            if value and key == "monthly":
                parts.append("monthly")
            elif not value and key == "use_credit":
                parts.append("cash")
            elif value and key == "is_monthly":
                parts.append("monthly")
            elif not value and key == "is_monthly":
                parts.append("not-monthly")
            continue
        parts.append(str(value))
    return " ".join(parts)


def load_journal(db_dir: Path | str) -> list[dict[str, Any]]:
    """Load journal entries. Missing or empty file → ``[]``."""
    path = journal_path(db_dir)
    if not path.exists():
        return []
    text = path.read_text().strip()
    if not text:
        return []
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError(f"Invalid journal format in {path}: expected a list")
    return data


def list_entries(db_dir: Path | str) -> list[dict[str, Any]]:
    """Return journal entries (alias for :func:`load_journal`)."""
    return load_journal(db_dir)


def write_journal(db_dir: Path | str, entries: list[dict[str, Any]]) -> None:
    """Overwrite the journal with ``entries``. Empty list removes the file."""
    path = journal_path(db_dir)
    if not entries:
        if path.exists():
            path.unlink()
        return
    path.write_text(json.dumps(entries, indent=2) + "\n")


def clear_journal(db_dir: Path | str) -> None:
    """Remove all journal entries."""
    write_journal(db_dir, [])


def status(db_dir: Path | str, *, raw: bool = False) -> dict[str, Any]:
    """
    Summarize unrecorded changes since the last ``record`` commit.

    Returns a dict with:
    - ``entries``: journal entry dicts
    - ``displays``: short display lines for each entry
    - ``unrecorded``: True if journal is non-empty or tracked files are dirty
    - ``git_dirty``: True if tracked DB files differ from HEAD
    - ``hand_edited``: True if git dirty with an empty journal
    - ``diff``: raw ``git diff`` when ``raw=True`` and ``hand_edited``
    """
    db_dir = Path(db_dir)
    # Housekeeping .gitignore must not surface as user-facing "unrecorded".
    if is_git_repo(db_dir):
        commit_gitignore_housekeeping(db_dir)

    entries = load_journal(db_dir)
    displays = [
        entry.get("display")
        or format_display(entry.get("op", "?"), entry.get("args") or {})
        for entry in entries
    ]
    git_dirty = has_uncommitted_db_changes(db_dir)
    hand_edited = git_dirty and not entries
    result: dict[str, Any] = {
        "entries": entries,
        "displays": displays,
        "unrecorded": bool(entries) or git_dirty,
        "git_dirty": git_dirty,
        "hand_edited": hand_edited,
    }
    if raw and hand_edited:
        result["diff"] = diff_tracked_files(db_dir)
    return result


def append_entry(
    db_dir: Path | str,
    op: str,
    args: dict[str, Any],
    display: str | None = None,
) -> dict[str, Any]:
    """Append one replayable entry. Returns the entry that was written."""
    entry = {
        "op": op,
        "args": args,
        "display": display if display is not None else format_display(op, args),
    }
    entries = load_journal(db_dir)
    entries.append(entry)
    write_journal(db_dir, entries)
    return entry


def _replay_entry(db_dir: Path, entry: dict[str, Any]) -> None:
    """Apply one journal entry without writing to the journal."""
    from amount_partition.client.local_budget_client import LocalBudgetManagerClient

    client = LocalBudgetManagerClient(str(db_dir), journal=False)
    op = entry["op"]
    args = entry.get("args") or {}
    method = getattr(client, op, None)
    if method is None:
        raise ValueError(f"Cannot replay unknown journal op: {op}")
    method(**args)


def undo(db_dir: Path | str, n: int = 1) -> list[dict[str, Any]]:
    """
    Undo the last ``n`` journaled actions.

    Restores tracked DB files from ``HEAD``, replays ``journal[:-n]``,
    and rewrites the journal. Returns the undone entries.

    Raises ``ValueError`` if the journal is empty or ``n`` is invalid.
    """
    db_dir = Path(db_dir)
    if n < 1:
        raise ValueError(f"n must be at least 1, got {n}")

    entries = load_journal(db_dir)
    if not entries:
        raise ValueError("Nothing to undo: journal is empty")
    if n > len(entries):
        raise ValueError(
            f"Cannot undo {n} action(s); journal only has {len(entries)}"
        )

    remaining = entries[:-n]
    undone = entries[-n:]

    restore_tracked_files(db_dir)
    for entry in remaining:
        _replay_entry(db_dir, entry)
    write_journal(db_dir, remaining)
    return undone


def _commit_message_from_journal(entries: list[dict[str, Any]]) -> str:
    """Build default subject with a bullet body of journal displays."""
    displays = [
        entry.get("display")
        or format_display(entry.get("op", "?"), entry.get("args") or {})
        for entry in entries
    ]
    displays = [d for d in displays if d]
    if not displays:
        return DEFAULT_RECORD_MESSAGE
    body = "\n".join(f"- {d}" for d in displays)
    return f"{DEFAULT_RECORD_MESSAGE}\n\n{body}"


def record(db_dir: Path | str, message: str | None = None) -> dict[str, Any]:
    """
    Commit tracked DB files as a checkpoint and clear the journal.

    Default commit message uses ``DEFAULT_RECORD_MESSAGE`` as subject and a
    bullet body of journal display lines; ``message`` overrides. Falls back
    to subject-only when the journal has no displays.

    Returns a dict with ``committed`` (bool) and ``message`` (str | None).
    When there is nothing to commit (clean tree + empty journal), returns
    ``{"committed": False, "message": None, "detail": "Nothing to record"}``.
    """
    db_dir = Path(db_dir)
    entries = load_journal(db_dir)
    dirty = has_uncommitted_db_changes(db_dir)

    if not dirty and not entries:
        return {
            "committed": False,
            "message": None,
            "detail": "Nothing to record",
        }

    commit_message = message if message is not None else _commit_message_from_journal(entries)
    if not commit_db_files(db_dir, commit_message):
        return {
            "committed": False,
            "message": None,
            "detail": "Nothing to record",
        }

    clear_journal(db_dir)
    return {"committed": True, "message": commit_message}
