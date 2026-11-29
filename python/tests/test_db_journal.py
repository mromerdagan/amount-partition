import shutil
import tempfile
import unittest
from pathlib import Path

from amount_partition.api import BudgetManagerApi
from amount_partition.client.local_budget_client import LocalBudgetManagerClient
from amount_partition.db_git import GITIGNORE_CONTENTS
from amount_partition.db_journal import (
    JOURNAL_FILENAME,
    append_entry,
    clear_journal,
    format_display,
    list_entries,
    load_journal,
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
        # Checkpoint-equivalent: manually commit so HEAD has the deposit,
        # then clear journal as `record` would.
        import subprocess
        subprocess.run(
            ["git", "-C", str(self.db_path), "add", "--", "partition", "goals", "periodic"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-C", str(self.db_path), "commit", "-m", "checkpoint"],
            check=True,
            capture_output=True,
        )
        clear_journal(self.db_path)

        self.client.new_box("vacation")
        self.client.add_to_balance("vacation", 100)
        self.client.spend("vacation", 30)

        self.client.undo(1)
        balances = self.client.get_balances()
        self.assertEqual(balances["vacation"].amount, 100)
        self.assertEqual(balances["free"].amount, 900)
        self.assertEqual(len(list_entries(self.db_path)), 2)


if __name__ == "__main__":
    unittest.main()
