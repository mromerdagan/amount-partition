import requests
from amount_partition.client.budget_manager_client import BudgetManagerClient
from amount_partition.models import BalanceFactory, Target, PeriodicDeposit
from amount_partition.schemas import TargetResponse, PeriodicDepositResponse

class RemoteBudgetManagerClient(BudgetManagerClient):

    def __init__(self, rest_api_url: str, db_path: str):
        self.api_url = rest_api_url
        self.db_path = db_path
        
    def _raise_for_detailed_status(self, response):
        """Handle response and extract error messages for non-200 status codes"""
        if response.status_code != 200:
            try:
                error_message = response.json().get("detail", "Unknown error")
            except Exception:
                error_message = response.text
            error_message = f"Error {response.status_code}: {error_message}"
            raise RuntimeError(error_message)
    
    def list_balances(self):
        response = requests.get(f"{self.api_url}/list_balances", params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def get_balances(self):
        response = requests.get(f"{self.api_url}/balances", params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return {
            balance_name: BalanceFactory.from_json(d)
            for balance_name, d in response.json().items()
        }
    
    def get_targets(self):
        response = requests.get(f"{self.api_url}/targets", params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return {
            target_name: Target.from_target_response(TargetResponse(**target_response))
            for target_name, target_response in response.json().items()
        }
    
    def get_recurring(self):
        response = requests.get(f"{self.api_url}/recurring", params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return {
            name: PeriodicDeposit.from_periodic_deposit_response(PeriodicDepositResponse(**periodic_response))
            for name, periodic_response in response.json().items()
        }
    
    def deposit(self, amount: int, monthly: bool = False):
        data = {
            "amount": amount,
            "monthly": monthly
        }
        response = requests.post(f"{self.api_url}/deposit", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def withdraw(self, amount: int = 0):
        data = {"amount": amount}
        response = requests.post(f"{self.api_url}/withdraw", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def add_to_balance(self, boxname: str, amount: int):
        data = {
            "boxname": boxname,
            "amount": amount
        }
        response = requests.post(f"{self.api_url}/add_to_balance", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def spend(self, boxname: str, amount=None, use_credit: bool = True):
        # None/0 means spend-all on the server (SpendRequest.amount defaults to 0).
        wire_amount = 0 if amount is None else amount
        data = {"boxname": boxname, "amount": wire_amount, "use_credit": use_credit}
        response = requests.post(f"{self.api_url}/spend", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def transfer_between_balances(self, from_box: str, to_box: str, amount: int):
        data = {"from_box": from_box, "to_box": to_box, "amount": amount}
        response = requests.post(f"{self.api_url}/transfer_between_balances", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def new_box(self, boxname: str):
        data = {"boxname": boxname}
        response = requests.post(f"{self.api_url}/new_box", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def remove_box(self, boxname: str):
        data = {"boxname": boxname}
        response = requests.post(f"{self.api_url}/remove_box", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def rename_box(self, old_name: str, new_name: str):
        data = {"old_name": old_name, "new_name": new_name}
        response = requests.post(f"{self.api_url}/rename_box", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def set_target(self, boxname: str, goal: int, due: str):
        data = {
            "boxname": boxname,
            "goal": goal,
            "due": due
        }
        response = requests.post(f"{self.api_url}/set_target", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def remove_target(self, name: str):
        data = {"name": name}
        response = requests.post(f"{self.api_url}/remove_target", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def set_recurring(self, boxname: str, monthly: int, target: int):
        data = {
            "boxname": boxname,
            "monthly": monthly,
            "target": target
        }
        response = requests.post(f"{self.api_url}/set_recurring", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def remove_recurring(self, boxname: str):
        data = {"boxname": boxname}
        response = requests.post(f"{self.api_url}/remove_recurring", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def new_loan(self, amount: int, due: str):
        data = {
            "amount": amount,
            "due": due
        }
        response = requests.post(f"{self.api_url}/new_loan", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def create_db(self, db_dir: str):
        data = {"location": db_dir}
        response = requests.post(f"{self.api_url}/create_db", json=data)
        self._raise_for_detailed_status(response)
        return response.json()
    
    def export_json(self):
        params = {"db_dir": self.db_path}
        response = requests.get(f"{self.api_url}/export_json", params=params)
        self._raise_for_detailed_status(response)
        return response.json()

    def import_json(self, data: dict):
        response = requests.post(f"{self.api_url}/import_json", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()
    
    def plan_deposits(self, skip: str, is_monthly: bool, amount_to_use: int):
        data = {
            "skip": skip,
            "is_monthly": is_monthly,
            "amount_to_use": amount_to_use
        }
        response = requests.post(f"{self.api_url}/plan_deposits", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        payload = response.json()

        return payload.get("plan", {})

    def plan_and_apply(self, skip: str, is_monthly: bool, amount_to_use: int):
        data = {
            "skip": skip,
            "is_monthly": is_monthly,
            "amount_to_use": amount_to_use
        }
        response = requests.post(f"{self.api_url}/plan_and_apply", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        payload = response.json()
        return payload.get("plan", {})
    
    def new_instalment(self, instalment_name: str, from_balance: str, num_instalments: int, monthly_payment: int):
        data = {
            "instalment_name": instalment_name,
            "from_balance": from_balance,
            "num_instalments": num_instalments,
            "monthly_payment": monthly_payment
        }
        response = requests.post(f"{self.api_url}/new_instalment", json=data, params={"db_dir": self.db_path})
        self._raise_for_detailed_status(response)
        return response.json()

    def undo(self, n: int = 1):
        response = requests.post(
            f"{self.api_url}/undo",
            params={"db_dir": self.db_path, "n": n},
        )
        self._raise_for_detailed_status(response)
        return response.json().get("undone", [])

    def record(self, message: str | None = None):
        params = {"db_dir": self.db_path}
        if message is not None:
            params["message"] = message
        response = requests.post(f"{self.api_url}/record", params=params)
        self._raise_for_detailed_status(response)
        return response.json()

    def status(self, raw: bool = False):
        params = {"db_dir": self.db_path, "raw": str(raw).lower()}
        response = requests.get(f"{self.api_url}/status", params=params)
        self._raise_for_detailed_status(response)
        return response.json()

if __name__ == "__main__":
    import json
    api_url = "http://127.0.0.1:8002"
    db_path = "/tmp/partition-bp/"
    client = RemoteBudgetManagerClient(api_url, db_path)
    client.deposit(1000)
    print(client.get_balances())    
    print(client.plan_and_apply("", True, 1000))
    print(client.get_balances())    
