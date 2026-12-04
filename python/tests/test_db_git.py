import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from amount_partition.api import BudgetManagerApi
from amount_partition.db_git import (
    BASELINE_COMMIT_MESSAGE,
    GITIGNORE_COMMIT_MESSAGE,
    INITIAL_COMMIT_MESSAGE,
    diff_tracked_files,
    ensure_db_git,
    has_commits,
    has_uncommitted_db_changes,
    is_git_repo,
)


def _git(db_dir: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(db_dir), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


class TestCreateDbInitializesGit(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "test_db"

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def test_create_db_inits_git_with_initial_commit(self):
        BudgetManagerApi.create_db(str(self.db_path))

        self.assertTrue(is_git_repo(self.db_path))
        self.assertTrue(has_commits(self.db_path))
        self.assertTrue((self.db_path / ".gitignore").exists())
        self.assertEqual((self.db_path / ".gitignore").read_text(), "*.tmp\njournal.json\n")

        message = _git(self.db_path, "log", "-1", "--pretty=%s")
        self.assertEqual(message, INITIAL_COMMIT_MESSAGE)

        tracked = set(_git(self.db_path, "ls-files").splitlines())
        self.assertEqual(tracked, {"partition", "goals", "periodic", ".gitignore"})


class TestFromStorageEnsuresGit(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "legacy_db"

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def _write_legacy_db_without_git(self):
        """Create DB files without going through create_db (no git)."""
        self.db_path.mkdir(parents=True)
        (self.db_path / "partition").write_text("free 0 free\ncredit-spent 0 credit\n")
        (self.db_path / "goals").write_text("")
        (self.db_path / "periodic").write_text("")
        self.assertFalse(is_git_repo(self.db_path))

    def test_from_storage_inits_git_for_non_repo_db(self):
        self._write_legacy_db_without_git()

        manager = BudgetManagerApi.from_storage(str(self.db_path))
        self.assertIsInstance(manager, BudgetManagerApi)

        self.assertTrue(is_git_repo(self.db_path))
        self.assertTrue(has_commits(self.db_path))
        message = _git(self.db_path, "log", "-1", "--pretty=%s")
        self.assertEqual(message, BASELINE_COMMIT_MESSAGE)

    def test_from_storage_is_noop_when_already_a_repo(self):
        BudgetManagerApi.create_db(str(self.db_path))
        commit_before = _git(self.db_path, "rev-parse", "HEAD")

        # Dirty the working tree; ensure_db_git must not auto-commit it.
        (self.db_path / "partition").write_text("free 100 free\ncredit-spent 0 credit\n")

        BudgetManagerApi.from_storage(str(self.db_path))
        commit_after = _git(self.db_path, "rev-parse", "HEAD")
        self.assertEqual(commit_before, commit_after)
        dirty = subprocess.run(
            ["git", "-C", str(self.db_path), "diff", "--quiet"],
            capture_output=True,
        )
        self.assertNotEqual(dirty.returncode, 0)

    def test_inits_nested_repo_inside_parent_git_repo(self):
        """Parent repo must not prevent DB-dir git init."""
        parent = Path(self.tempdir)
        subprocess.run(["git", "init"], cwd=parent, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.name", "parent"],
            cwd=parent,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "parent@localhost"],
            cwd=parent,
            check=True,
            capture_output=True,
        )

        self._write_legacy_db_without_git()
        # Inside parent worktree, but not its own root
        self.assertFalse(is_git_repo(self.db_path))

        BudgetManagerApi.from_storage(str(self.db_path))
        self.assertTrue(is_git_repo(self.db_path))
        self.assertEqual(
            Path(_git(self.db_path, "rev-parse", "--show-toplevel")).resolve(),
            self.db_path.resolve(),
        )


class TestEnsureDbGitIdempotent(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "db"

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def test_second_ensure_does_not_create_extra_commit(self):
        BudgetManagerApi.create_db(str(self.db_path))
        count_before = int(_git(self.db_path, "rev-list", "--count", "HEAD"))

        ensure_db_git(self.db_path, initial=True)
        count_after = int(_git(self.db_path, "rev-list", "--count", "HEAD"))
        self.assertEqual(count_before, 1)
        self.assertEqual(count_after, 1)

    def test_ensure_commits_untracked_gitignore_only(self):
        BudgetManagerApi.create_db(str(self.db_path))
        # Simulate a legacy DB repo that never tracked .gitignore.
        _git(self.db_path, "rm", "--cached", ".gitignore")
        _git(self.db_path, "commit", "-m", "drop gitignore")
        self.assertTrue((self.db_path / ".gitignore").exists())
        self.assertTrue(has_uncommitted_db_changes(self.db_path))

        ensure_db_git(self.db_path)
        self.assertFalse(has_uncommitted_db_changes(self.db_path))
        self.assertEqual(_git(self.db_path, "log", "-1", "--pretty=%s"), GITIGNORE_COMMIT_MESSAGE)

    def test_diff_tracked_files_includes_untracked(self):
        BudgetManagerApi.create_db(str(self.db_path))
        _git(self.db_path, "rm", "--cached", ".gitignore")
        _git(self.db_path, "commit", "-m", "drop gitignore")

        diff = diff_tracked_files(self.db_path)
        self.assertIn("journal.json", diff)
        self.assertIn(".gitignore", diff)


if __name__ == "__main__":
    unittest.main()
