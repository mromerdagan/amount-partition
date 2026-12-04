import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from amount_partition.api import BudgetManagerApi
from amount_partition.client.local_budget_client import LocalBudgetManagerClient
from amount_partition.db_git import GITIGNORE_CONTENTS
from amount_partition.db_journal import (
    DEFAULT_RECORD_MESSAGE,
    JOURNAL_FILENAME,
    append_entry,
    clear_journal,
    format_display,
    list_entries,
    load_journal,
    record,
    status,
    undo,
)


class TestJournalModule(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "db"
        BudgetManagerApi.create_db(str(self.db_path))

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def test_gitignore_includes_journal(self):
        self.assertEqual((self.db_path / ".gitignore").read_text(), GITIGNORE_CONTENTS)
        self.assertIn(JOURNAL_FILENAME, GITIGNORE_CONTENTS)

    def test_append_load_clear(self):
        self.assertEqual(load_journal(self.db_path), [])

        entry = append_entry(self.db_path, "spend", {"boxname": "vacation", "amount": 100})
        self.assertEqual(entry["op"], "spend")
        self.assertEqual(entry["display"], "spend vacation 100")
        self.assertEqual(list_entries(self.db_path), [entry])

        append_entry(self.db_path, "deposit", {"amount": 50, "monthly": False})
        self.assertEqual(len(load_journal(self.db_path)), 2)

        clear_journal(self.db_path)
        self.assertEqual(load_journal(self.db_path), [])
        self.assertFalse((self.db_path / JOURNAL_FILENAME).exists())

    def test_format_display(self):
        self.assertEqual(
            format_display("spend", {"boxname": "vacation", "amount": 100, "use_credit": True}),
            "spend vacation 100",
        )
        self.assertEqual(
            format_display("spend", {"boxname": "vacation", "amount": 100, "use_credit": False}),
            "spend vacation 100 cash",
        )
        self.assertEqual(
            format_display("deposit", {"amount": 1000, "monthly": True}),
            "deposit 1000 monthly",
        )


class TestJournalWireAppend(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "db"
        self.client = LocalBudgetManagerClient(str(self.db_path))
        self.client.create_db(str(self.db_path))

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def test_mutations_append_one_entry_each(self):
        self.client.new_box("vacation")
        self.client.deposit(1000)
        self.client.add_to_balance("vacation", 300)
        self.client.spend("vacation", 50)

        entries = list_entries(self.db_path)
        self.assertEqual(len(entries), 4)
        self.assertEqual([e["op"] for e in entries], [
            "new_box", "deposit", "add_to_balance", "spend",
        ])
        self.assertEqual(entries[3]["display"], "spend vacation 50")

    def test_journal_disabled_skips_append(self):
        silent = LocalBudgetManagerClient(str(self.db_path), journal=False)
        silent.new_box("car")
        self.assertEqual(list_entries(self.db_path), [])

    def test_failed_mutation_does_not_journal(self):
        with self.assertRaises(Exception):
            self.client.spend("missing-box", 10)
        self.assertEqual(list_entries(self.db_path), [])


class TestUndo(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "db"
        self.client = LocalBudgetManagerClient(str(self.db_path))
        self.client.create_db(str(self.db_path))

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def test_undo_last_action(self):
        self.client.new_box("vacation")
        self.client.deposit(500)
        self.client.add_to_balance("vacation", 200)

        undone = self.client.undo(1)
        self.assertEqual(len(undone), 1)
        self.assertEqual(undone[0]["op"], "add_to_balance")

        balances = self.client.get_balances()
        self.assertEqual(balances["vacation"].amount, 0)
        self.assertEqual(balances["free"].amount, 500)

        entries = list_entries(self.db_path)
        self.assertEqual([e["op"] for e in entries], ["new_box", "deposit"])

    def test_undo_n(self):
        self.client.new_box("vacation")
        self.client.deposit(500)
        self.client.add_to_balance("vacation", 200)
        self.client.spend("vacation", 50)

        self.client.undo(2)
        balances = self.client.get_balances()
        self.assertEqual(balances["vacation"].amount, 0)
        self.assertEqual(balances["free"].amount, 500)
        self.assertEqual(
            [e["op"] for e in list_entries(self.db_path)],
            ["new_box", "deposit"],
        )

    def test_undo_empty_journal_errors(self):
        with self.assertRaises(ValueError) as ctx:
            undo(self.db_path, 1)
        self.assertIn("empty", str(ctx.exception).lower())

    def test_undo_n_too_large_errors(self):
        self.client.new_box("vacation")
        with self.assertRaises(ValueError) as ctx:
            self.client.undo(5)
        self.assertIn("5", str(ctx.exception))

    def test_undo_restores_then_replays(self):
        """After undo, remaining journal still applies on top of HEAD."""
        self.client.deposit(1000)
        self.client.record()

        self.client.new_box("vacation")
        self.client.add_to_balance("vacation", 100)
        self.client.spend("vacation", 30)

        self.client.undo(1)
        balances = self.client.get_balances()
        self.assertEqual(balances["vacation"].amount, 100)
        self.assertEqual(balances["free"].amount, 900)
        self.assertEqual(len(list_entries(self.db_path)), 2)


class TestStatus(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "db"
        self.client = LocalBudgetManagerClient(str(self.db_path))
        self.client.create_db(str(self.db_path))

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def test_status_clean(self):
        st = self.client.status()
        self.assertFalse(st["unrecorded"])
        self.assertFalse(st["git_dirty"])
        self.assertFalse(st["hand_edited"])
        self.assertEqual(st["displays"], [])
        self.assertNotIn("diff", st)

    def test_status_shows_journal_bullets(self):
        self.client.new_box("vacation")
        self.client.deposit(100)
        self.client.add_to_balance("vacation", 50)
        self.client.spend("vacation", 25)

        st = self.client.status()
        self.assertTrue(st["unrecorded"])
        self.assertTrue(st["git_dirty"])
        self.assertFalse(st["hand_edited"])
        self.assertEqual(
            st["displays"],
            [
                "new_box vacation",
                "deposit 100",
                "add_to_balance vacation 50",
                "spend vacation 25",
            ],
        )

    def test_status_clean_after_record(self):
        self.client.deposit(50)
        self.client.record()
        st = self.client.status()
        self.assertFalse(st["unrecorded"])
        self.assertEqual(st["displays"], [])

    def test_status_hand_edited_with_raw_diff(self):
        partition = self.db_path / "partition"
        partition.write_text(partition.read_text() + "# note\n")

        st = status(self.db_path)
        self.assertTrue(st["unrecorded"])
        self.assertTrue(st["hand_edited"])
        self.assertEqual(st["displays"], [])
        self.assertNotIn("diff", st)

        st_raw = status(self.db_path, raw=True)
        self.assertTrue(st_raw["hand_edited"])
        self.assertIn("diff", st_raw)
        self.assertIn("# note", st_raw["diff"])

    def test_status_auto_commits_untracked_gitignore(self):
        subprocess.run(
            ["git", "-C", str(self.db_path), "rm", "--cached", ".gitignore"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-C", str(self.db_path), "commit", "-m", "drop gitignore"],
            check=True,
            capture_output=True,
        )
        st = status(self.db_path)
        self.assertFalse(st["unrecorded"])
        self.assertFalse(st["hand_edited"])
        self.assertEqual(st["displays"], [])


class TestRecord(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.mkdtemp()
        self.db_path = Path(self.tempdir) / "db"
        self.client = LocalBudgetManagerClient(str(self.db_path))
        self.client.create_db(str(self.db_path))

    def tearDown(self):
        shutil.rmtree(self.tempdir)

    def _git_log_subject(self) -> str:
        import subprocess
        return subprocess.run(
            ["git", "-C", str(self.db_path), "log", "-1", "--pretty=%s"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def _git_log_body(self) -> str:
        import subprocess
        return subprocess.run(
            ["git", "-C", str(self.db_path), "log", "-1", "--pretty=%B"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def test_record_noop_when_clean(self):
        result = self.client.record()
        self.assertFalse(result["committed"])
        self.assertIn("Nothing to record", result["detail"])

    def test_record_commits_and_clears_journal(self):
        self.client.new_box("vacation")
        self.client.deposit(500)
        self.client.add_to_balance("vacation", 100)

        result = self.client.record()
        self.assertTrue(result["committed"])
        expected = (
            f"{DEFAULT_RECORD_MESSAGE}\n"
            "\n"
            "- new_box vacation\n"
            "- deposit 500\n"
            "- add_to_balance vacation 100"
        )
        self.assertEqual(result["message"], expected)
        self.assertEqual(load_journal(self.db_path), [])
        self.assertFalse((self.db_path / JOURNAL_FILENAME).exists())
        self.assertEqual(self._git_log_subject(), DEFAULT_RECORD_MESSAGE)
        self.assertEqual(self._git_log_body(), result["message"])

    def test_record_custom_message(self):
        self.client.deposit(100)
        result = self.client.record("checkpoint after deposit")
        self.assertTrue(result["committed"])
        self.assertEqual(result["message"], "checkpoint after deposit")
        self.assertEqual(self._git_log_subject(), "checkpoint after deposit")
        self.assertEqual(load_journal(self.db_path), [])

    def test_record_fallback_message_when_journal_empty_but_dirty(self):
        # Hand-edit a tracked file without journaling.
        partition = self.db_path / "partition"
        partition.write_text(partition.read_text() + "# note\n")
        result = record(self.db_path)
        self.assertTrue(result["committed"])
        self.assertEqual(result["message"], DEFAULT_RECORD_MESSAGE)
        self.assertEqual(self._git_log_subject(), DEFAULT_RECORD_MESSAGE)

    def test_record_second_call_is_noop(self):
        self.client.deposit(50)
        self.assertTrue(self.client.record()["committed"])
        again = self.client.record()
        self.assertFalse(again["committed"])


if __name__ == "__main__":
    unittest.main()
