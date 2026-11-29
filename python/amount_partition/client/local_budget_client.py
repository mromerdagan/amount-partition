from typing import Optional
from amount_partition.api import BudgetManagerApi
from amount_partition.client.budget_manager_client import BudgetManagerClient
from amount_partition.db_journal import (
    append_entry,
    record as journal_record,
    status as journal_status,
    undo as journal_undo,
)


class LocalBudgetManagerClient(BudgetManagerClient):

    def __init__(self, db_dir: str = '.', *, journal: bool = True):
        self.db_dir = db_dir
        self._journal = journal

    def _record(self, op: str, args: dict) -> None:
        if self._journal:
            append_entry(self.db_dir, op, args)

    def create_db(self, db_dir: str):
        BudgetManagerApi.create_db(db_dir)
        return {"status": "created", "location": db_dir}

    def list_balances(self):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        return manager.list_balances()

    def get_balances(self):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        return manager.balances

    def get_targets(self):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        return manager.get_targets()

    def get_recurring(self):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        return manager.get_recurring()

    def deposit(self, amount: int, monthly: bool = False):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.deposit(amount, monthly=monthly)
        manager.dump_data(self.db_dir)
        self._record("deposit", {"amount": amount, "monthly": monthly})
        return {"free": manager.balances['free'].amount}

    def withdraw(self, amount: int = 0):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.withdraw(amount)
        manager.dump_data(self.db_dir)
        self._record("withdraw", {"amount": amount})
        return {"free": manager.balances['free'].amount}

    def add_to_balance(self, boxname: str, amount: int):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.add_to_balance(boxname, amount)
        manager.dump_data(self.db_dir)
        self._record("add_to_balance", {"boxname": boxname, "amount": amount})
        return {
            "balance": manager.balances[boxname].amount,
            "free": manager.balances["free"].amount,
        }

    def spend(self, boxname: str, amount: Optional[int] = None, use_credit: bool = True):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        if amount is None:
            manager.spend(boxname, use_credit=use_credit)
        else:
            manager.spend(boxname, amount, use_credit=use_credit)
        manager.dump_data(self.db_dir)
        self._record("spend", {"boxname": boxname, "amount": amount, "use_credit": use_credit})
        return {
            "balance": manager.balances[boxname].amount,
            "credit-spent": manager.balances["credit-spent"].amount,
        }

    def transfer_between_balances(self, from_box: str, to_box: str, amount: int):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.transfer_between_balances(from_box, to_box, amount)
        manager.dump_data(self.db_dir)
        self._record(
            "transfer_between_balances",
            {"from_box": from_box, "to_box": to_box, "amount": amount},
        )
        return {
            "from_box": manager.balances[from_box].amount,
            "to_box": manager.balances[to_box].amount,
        }

    def new_box(self, boxname: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.new_box(boxname)
        manager.dump_data(self.db_dir)
        self._record("new_box", {"boxname": boxname})
        return {"status": "ok"}

    def remove_box(self, boxname: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.remove_box(boxname)
        manager.dump_data(self.db_dir)
        self._record("remove_box", {"boxname": boxname})
        return {"status": "ok"}

    def rename_box(self, old_name: str, new_name: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.rename_box(old_name, new_name)
        manager.dump_data(self.db_dir)
        self._record("rename_box", {"old_name": old_name, "new_name": new_name})
        return {"status": "ok"}

    def set_target(self, boxname: str, goal: int, due: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.set_target(boxname, goal, due)
        manager.dump_data(self.db_dir)
        self._record("set_target", {"boxname": boxname, "goal": goal, "due": due})
        return {"status": "ok"}

    def remove_target(self, name: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.remove_target(name)
        manager.dump_data(self.db_dir)
        self._record("remove_target", {"name": name})
        return {"status": "ok"}

    def set_recurring(self, boxname: str, monthly: int, target: int):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.set_recurring(boxname, monthly, target)
        manager.dump_data(self.db_dir)
        self._record(
            "set_recurring",
            {"boxname": boxname, "monthly": monthly, "target": target},
        )
        return {"status": "ok"}

    def remove_recurring(self, boxname: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.remove_recurring(boxname)
        manager.dump_data(self.db_dir)
        self._record("remove_recurring", {"boxname": boxname})
        return {"status": "ok"}

    def new_loan(self, amount: int, due: str):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.new_loan(amount, due)
        manager.dump_data(self.db_dir)
        self._record("new_loan", {"amount": amount, "due": due})
        return {"status": "ok"}

    def export_json(self):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        return manager.to_json()

    def import_json(self, data: dict):
        manager = BudgetManagerApi.from_json(data)
        manager.dump_data(self.db_dir)
        self._record("import_json", {"data": data})
        return {"status": "imported", "db_dir": self.db_dir}

    def plan_deposits(self, skip: str, is_monthly: bool, amount_to_use: int):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        return manager.plan_deposits(skip, is_monthly, amount_to_use)

    def plan_and_apply(self, skip: str, is_monthly: bool, amount_to_use: int):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        data = manager.plan_and_apply(skip, is_monthly, amount_to_use)
        manager.dump_data(self.db_dir)
        self._record(
            "plan_and_apply",
            {"skip": skip, "is_monthly": is_monthly, "amount_to_use": amount_to_use},
        )
        return data

    def new_instalment(self, instalment_name: str, from_balance: str, num_instalments: int, monthly_payment: int):
        manager = BudgetManagerApi.from_storage(self.db_dir)
        manager.new_instalment(instalment_name, from_balance, num_instalments, monthly_payment)
        manager.dump_data(self.db_dir)
        self._record(
            "new_instalment",
            {
                "instalment_name": instalment_name,
                "from_balance": from_balance,
                "num_instalments": num_instalments,
                "monthly_payment": monthly_payment,
            },
        )
        return {"status": "ok"}

    def undo(self, n: int = 1):
        """Undo the last ``n`` journaled mutations. Returns the undone entries."""
        return journal_undo(self.db_dir, n)

    def record(self, message: Optional[str] = None):
        """Commit tracked DB files and clear the journal."""
        return journal_record(self.db_dir, message)

    def status(self, raw: bool = False):
        """Unrecorded journal bullets / dirty state since last record."""
        return journal_status(self.db_dir, raw=raw)


if __name__ == "__main__":
    manager = LocalBudgetManagerClient("/tmp/partition-bp")
    manager.new_box("t4")
