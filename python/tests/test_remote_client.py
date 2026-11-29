import unittest
from unittest.mock import patch, Mock
from amount_partition.client.remote_budget_client import RemoteBudgetManagerClient
from datetime import datetime
from amount_partition.models import Target

class TestRemoteBudgetManagerClient(unittest.TestCase):

    def setUp(self):
        self.client = RemoteBudgetManagerClient("http://fake-api", db_path="/tmp/budget")

    @patch("amount_partition.client.remote_budget_client.requests.get")
    def test_get_balances(self, mock_get):
        mock_response = Mock()
        mock_response.json.return_value = {"free":{"name": "free", "amount": 100, "type": "free"}, "vacation": {"name": "vacation", "amount": 50, "type": "regular"}}
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.get_balances()
        self.assertEqual(result["free"].amount, 100)
        self.assertEqual(result["vacation"].amount, 50)
        mock_get.assert_called_once_with("http://fake-api/balances", params={"db_dir": "/tmp/budget"})

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_deposit(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"free": 200}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.deposit(100, monthly=True)
        self.assertEqual(result["free"], 200)
        mock_post.assert_called_once_with(
            "http://fake-api/deposit",
            json={"amount": 100, "monthly": True},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.get")
    def test_list_balances(self, mock_get):
        mock_response = Mock()
        mock_response.json.return_value = ["free", "vacation"]
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.list_balances()
        self.assertEqual(result, ["free", "vacation"])
        mock_get.assert_called_once_with("http://fake-api/list_balances", params={"db_dir": "/tmp/budget"})

    @patch("amount_partition.client.remote_budget_client.requests.get")
    def test_get_targets(self, mock_get):
        mock_response = Mock()
        mock_response.json.return_value = {
            "vacation": {
                "name": "vacation",
                "goal": 500,
                "due": "2030-01"
            }
        }
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.get_targets()
        self.assertIn("vacation", result)
        self.assertIsInstance(result["vacation"], Target)
        self.assertEqual(result["vacation"].goal, 500)
        self.assertEqual(result["vacation"].due, datetime(2030, 1, 1))
        mock_get.assert_called_once_with("http://fake-api/targets", params={"db_dir": "/tmp/budget"})

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_set_target(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "ok"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.set_target("vacation", 500, "2030-01")
        self.assertEqual(result["status"], "ok")
        mock_post.assert_called_once_with(
            "http://fake-api/set_target",
            json={"boxname": "vacation", "goal": 500, "due": "2030-01"},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_remove_target(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "ok"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.remove_target("vacation")
        self.assertEqual(result["status"], "ok")
        mock_post.assert_called_once_with(
            "http://fake-api/remove_target",
            json={"name": "vacation"},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_withdraw(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"free": 0}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.withdraw(50)
        self.assertEqual(result["free"], 0)
        mock_post.assert_called_once_with(
            "http://fake-api/withdraw",
            json={"amount": 50},
            params={"db_dir": "/tmp/budget"}
        )
    
    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_add_to_balance(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"balance": 100, "free": 900}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.add_to_balance("vacation", 100)
        self.assertEqual(result["balance"], 100)
        mock_post.assert_called_once_with(
            "http://fake-api/add_to_balance",
            json={"boxname": "vacation", "amount": 100},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_new_box(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "ok"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.new_box("newbox")
        self.assertEqual(result["status"], "ok")
        mock_post.assert_called_once_with(
            "http://fake-api/new_box",
            json={"boxname": "newbox"},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_remove_box(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "ok"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.remove_box("oldbox")
        self.assertEqual(result["status"], "ok")
        mock_post.assert_called_once_with(
            "http://fake-api/remove_box",
            json={"boxname": "oldbox"},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_rename_box(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "ok"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.rename_box("oldbox", "newbox")
        self.assertEqual(result["status"], "ok")
        mock_post.assert_called_once_with(
            "http://fake-api/rename_box",
            json={"old_name": "oldbox", "new_name": "newbox"},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_new_loan(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "ok"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.new_loan(500, "2030-01")
        self.assertEqual(result["status"], "ok")
        mock_post.assert_called_once_with(
            "http://fake-api/new_loan",
            json={"amount": 500, "due": "2030-01"},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_create_db(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"status": "created", "location": "/tmp/db"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.create_db("/tmp/db")
        self.assertEqual(result["status"], "created")
        mock_post.assert_called_once_with(
            "http://fake-api/create_db",
            json={"location": "/tmp/db"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_spend(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"balance": 0, "credit-spent": 0}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.spend("vacation", 50, use_credit=True)
        self.assertEqual(result["balance"], 0)
        mock_post.assert_called_once_with(
            "http://fake-api/spend",
            json={"boxname": "vacation", "amount": 50, "use_credit": True},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_spend_none_maps_to_zero(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"balance": 0, "credit-spent": 100}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.spend("vacation")
        self.assertEqual(result["credit-spent"], 100)
        mock_post.assert_called_once_with(
            "http://fake-api/spend",
            json={"boxname": "vacation", "amount": 0, "use_credit": True},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_plan_deposits_unwraps_plan(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "ok",
            "plan": {"vacation": 750, "new-car": 100},
            "total": 850,
        }
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.plan_deposits("", True, 0)
        self.assertEqual(result, {"vacation": 750, "new-car": 100})
        mock_post.assert_called_once_with(
            "http://fake-api/plan_deposits",
            json={"skip": "", "is_monthly": True, "amount_to_use": 0},
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.get")
    def test_export_json(self, mock_get):
        payload = {"partition": {"free": {"amount": 0, "type": "free"}}, "goals": {}, "periodic": {}}
        mock_response = Mock()
        mock_response.json.return_value = payload
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.export_json()
        self.assertEqual(result, payload)
        mock_get.assert_called_once_with(
            "http://fake-api/export_json",
            params={"db_dir": "/tmp/budget"}
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_record(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {
            "committed": True,
            "message": "deposit 100",
        }
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.record("custom msg")
        self.assertTrue(result["committed"])
        mock_post.assert_called_once_with(
            "http://fake-api/record",
            params={"db_dir": "/tmp/budget", "message": "custom msg"},
        )

    @patch("amount_partition.client.remote_budget_client.requests.post")
    def test_record_without_message(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"committed": False, "detail": "Nothing to record"}
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        result = self.client.record()
        self.assertFalse(result["committed"])
        mock_post.assert_called_once_with(
            "http://fake-api/record",
            params={"db_dir": "/tmp/budget"},
        )

    @patch("amount_partition.client.remote_budget_client.requests.get")
    def test_status(self, mock_get):
        mock_response = Mock()
        mock_response.json.return_value = {
            "displays": ["spend vacation 100"],
            "unrecorded": True,
            "git_dirty": True,
            "hand_edited": False,
            "entries": [{"op": "spend", "display": "spend vacation 100"}],
        }
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.status()
        self.assertTrue(result["unrecorded"])
        self.assertEqual(result["displays"], ["spend vacation 100"])
        mock_get.assert_called_once_with(
            "http://fake-api/status",
            params={"db_dir": "/tmp/budget", "raw": "false"},
        )

    @patch("amount_partition.client.remote_budget_client.requests.get")
    def test_status_raw(self, mock_get):
        mock_response = Mock()
        mock_response.json.return_value = {
            "displays": [],
            "unrecorded": True,
            "git_dirty": True,
            "hand_edited": True,
            "entries": [],
            "diff": "diff --git a/partition b/partition\n",
        }
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.client.status(raw=True)
        self.assertTrue(result["hand_edited"])
        self.assertIn("diff", result)
        mock_get.assert_called_once_with(
            "http://fake-api/status",
            params={"db_dir": "/tmp/budget", "raw": "true"},
        )


if __name__ == "__main__":
    unittest.main()
