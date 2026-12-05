import os
import json
import argparse
import cmd
import sys
import re
import shlex
from rich.console import Console
from rich.table import Table

from amount_partition.client.local_budget_client import LocalBudgetManagerClient
from amount_partition.client.remote_budget_client import RemoteBudgetManagerClient
from amount_partition.models import round_amount

console = Console()


class BudgetShell(cmd.Cmd):
    intro = "Welcome to Budget CLI. Type 'help' or '?' to list commands.\n"

    # Commands stay flat to invoke; help groups them by topic.
    COMMAND_GROUPS = (
        ("Inspect", ("list", "balances", "targets", "recurring", "status", "changes")),
        ("Money", ("deposit", "withdraw", "add", "spend", "transfer")),
        ("Boxes", ("new_box", "remove_box", "rename_box")),
        (
            "Planning",
            (
                "set_target",
                "remove_target",
                "set_recurring",
                "remove_recurring",
                "plan_deposits",
                "plan_and_apply_deposits",
            ),
        ),
        ("Credit", ("new_loan", "new_instalment")),
        ("DB / history", ("create_db", "export_json", "import_json", "undo", "record")),
        ("Shell", ("exit", "quit", "help")),
    )
    _HELP_HIDDEN = frozenset({"EOF"})

    def __init__(self, client):
        super().__init__()
        self.client = client
        
        # Set up the prompt with client information
        if isinstance(client, RemoteBudgetManagerClient):
            self._prompt_base = f"[budget|remote:{client.api_url}|db:{client.db_path}"
            self.db_location = client.db_path
        elif isinstance(client, LocalBudgetManagerClient):
            self._prompt_base = f"[budget|local|db:{client.db_dir}"
            self.db_location = client.db_dir
        else:
            self._prompt_base = "[budget"
            self.db_location = None
        self._refresh_prompt()

    def _refresh_prompt(self):
        marker = ""
        try:
            if self.client.status().get("unrecorded"):
                marker = "|unrecorded"
        except Exception:
            pass
        self.prompt = f"{self._prompt_base}{marker}] > "

    def postcmd(self, stop, line):
        self._refresh_prompt()
        return stop

    def _box_names(self):
        try:
            return list(self.client.list_balances())
        except Exception:
            return []

    def _complete_box_token(self, text):
        return [name for name in self._box_names() if name.startswith(text)]

    @staticmethod
    def _completing_arg_index(line, begidx):
        """0-based index of the argument after the command being completed."""
        prefix = line[:begidx]
        tokens = prefix.split()
        if not tokens:
            return 0
        if prefix.endswith((" ", "\t")):
            return len(tokens) - 1
        return len(tokens) - 2

    def _complete_box_at_positions(self, text, line, begidx, positions):
        if self._completing_arg_index(line, begidx) in positions:
            return self._complete_box_token(text)
        return []

    def _complete_skip_boxes(self, text, line, begidx):
        """Complete comma-separated box names after --skip."""
        prefix = line[:begidx]
        tokens = prefix.split()
        # cmd passes begidx at the start of the current token, so prefix ends before it.
        if not tokens or not prefix.endswith((" ", "\t")) or tokens[-1] != "--skip":
            return []
        head, _, tail = text.rpartition(",")
        matches = [name for name in self._box_names() if name.startswith(tail)]
        if head:
            return [f"{head},{name}" for name in matches]
        return matches

    def complete_add(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_spend(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_transfer(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0, 1})

    def complete_remove_box(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_rename_box(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_set_target(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_remove_target(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_set_recurring(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_remove_recurring(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {0})

    def complete_new_instalment(self, text, line, begidx, endidx):
        return self._complete_box_at_positions(text, line, begidx, {1})

    def complete_plan_deposits(self, text, line, begidx, endidx):
        return self._complete_skip_boxes(text, line, begidx)

    def complete_plan_and_apply_deposits(self, text, line, begidx, endidx):
        return self._complete_skip_boxes(text, line, begidx)

    def do_help(self, arg):
        "List commands by topic, or show help for one command. Usage: help [command]"
        if arg:
            return super().do_help(arg)

        available = {
            name[3:]
            for name in self.get_names()
            if name.startswith("do_") and name[3:] not in self._HELP_HIDDEN
        }
        grouped = set()
        console.print("[bold]Documented commands (type help <topic>):[/bold]\n")
        for title, commands in self.COMMAND_GROUPS:
            present = [c for c in commands if c in available]
            if not present:
                continue
            grouped.update(present)
            console.print(f"[cyan]{title}[/cyan]")
            console.print("  " + "  ".join(present))
            console.print()

        other = sorted(available - grouped)
        if other:
            console.print("[cyan]Other[/cyan]")
            console.print("  " + "  ".join(other))
            console.print()

    def do_exit(self, arg):
        "Exit the CLI"
        try:
            if self.client.status().get("unrecorded"):
                console.print(
                    "[yellow]Warning: unrecorded changes. Use 'record' to checkpoint.[/yellow]"
                )
        except Exception:
            pass
        return True

    def do_quit(self, arg):
        "Exit the CLI (alias for exit)"
        return self.do_exit(arg)

    def do_EOF(self, arg):
        "Exit on Ctrl-D"
        console.print()
        return self.do_exit(arg)

    def do_list(self, arg):
        "List all box names"
        try:
            box_names = self.client.list_balances()
            for name in box_names:
                console.print(f"- {name}")
        except Exception as e:
            console.print(f"[red]Error listing boxes: {e}[/red]")

    def do_balances(self, arg):
        "Show current balances"
        try:
            balances = self.client.get_balances()
        except Exception as e:
            console.print(f"[red]Error fetching balances: {e}[/red]")
            return

        table = Table(title="Balances")
        table.add_column("Box", style="cyan")
        table.add_column("Amount", style="magenta", justify="right")
        table.add_column("Type", style="green", justify="center")
        
        display_balance_callbacks = {
            "free": lambda balance: "F",
            "credit": lambda balance: "C",
            "instalment": lambda balance: f"I ({balance.monthly_payment})",
            "virtual": lambda balance: "V",
            "regular": lambda balance: ""
        }

        for name, balance in balances.items():
            show_balance_func = display_balance_callbacks.get(balance.type_)
            if not show_balance_func:
                console.print(f"[red]Error: Missing display function for balance type '{balance.type_}'[/red]")
                return
            table.add_row(name, str(balance.amount), display_balance_callbacks.get(balance.type_, lambda b: "")(balance))

        console.print(table)
    
    def do_targets(self, arg):
        " List all targets. Usage: list_targets [--curr-month-payed]"
        parts = arg.strip().split()
        curr_month_payed = True if len(parts) > 0 and parts[0] == "--curr-month-payed" else False
                
        "List all targets. Usage: list_targets"
        table = Table(title="Targets")
        table.add_column("Box", style="cyan")
        table.add_column("Goal", style="magenta", justify="right")
        table.add_column("Due", style="green")
        table.add_column("Current Balance", style="yellow", justify="right")
        table.add_column("Months Left", style="blue", justify="right")
        table.add_column("Monthly Payment", style="magenta", justify="right")
        
        try:
            targets = self.client.get_targets()
            balances = self.client.get_balances()
        except Exception as e:
            console.print(f"[red]Error fetching targets or balances: {e}[/red]")
            return

        for target_name, target in targets.items():
            name = target_name
            goal = target.goal
            due = target.due.strftime("%Y-%m")
            current_balance = balances.get(target_name).amount
            months_left = target.months_left(curr_month_payed)
            monthly_payment = target.monthly_payment(balance=current_balance, curr_month_payed=curr_month_payed)
            table.add_row(
                str(name), str(goal), str(due), str(current_balance), str(months_left), str(monthly_payment)
            )
        console.print(table)
    
    def do_recurring(self, arg):
        "List all recurring deposits"
        table = Table(title="Recurring Deposits")
        table.add_column("Name", style="cyan")
        table.add_column("Amount", style="magenta", justify="right")
        table.add_column("Target", style="green")
        table.add_column("Current Balance", style="yellow", justify="right")
        table.add_column("Months Remaining", style="blue", justify="right")
        
        try:
            recurring = self.client.get_recurring()
            balances = self.client.get_balances()
        except Exception as e:
            console.print(f"[red]Error fetching recurring deposits or balances: {e}[/red]")
            return

        for name, periodic in recurring.items():
            amount = periodic.amount
            target = periodic.target
            current_balance = balances.get(name).amount
            months_remaining = (
                round_amount((periodic.target - current_balance) / periodic.amount)
                if current_balance < periodic.target else ""
            )
            table.add_row(
                str(name), str(amount), str(target), str(current_balance), str(months_remaining)
            )
        console.print(table)   
    
    def do_deposit(self, arg):
        "Deposit an amount into 'free'. Usage: deposit <amount> [--monthly]"
        parts = arg.strip().split()
        if not parts:
            console.print("[red]Usage: deposit <amount> [--monthly][/red]")
            return
        try:
            amount = int(parts[0])
        except Exception:
            console.print("[red]Usage: deposit <amount> [--monthly][/red]")
            return
        monthly = False
        if len(parts) > 1 and parts[1] == "--monthly":
            monthly = True
        try:
            result = self.client.deposit(amount, monthly=monthly)
        except Exception as e:
            console.print(f"[red]Error depositing: {e}[/red]")
            return
        
        console.print(f"Deposited {amount}. New free balance: {result['free']}")
        if monthly:
            console.print("'credit-spent' merged into 'free'.")

    def do_withdraw(self, arg):
        "Withdraw an amount from 'free'. Usage: withdraw <amount>"
        try:
            amount = int(arg.strip())
        except Exception:
            console.print("[red]Usage: withdraw <amount>[/red]")
            return
        
        try:
            result = self.client.withdraw(amount)
        except Exception as e:
            console.print(f"[red]Error withdrawing: {e}[/red]")
            return
        console.print(f"Withdrew {amount}. New free balance: {result['free']}")

    def do_add(self, arg):
        "Add amount to a box. Usage: add <box> <amount>"
        parts = arg.strip().split()
        if len(parts) != 2:
            console.print("[red]Usage: add <box> <amount>[/red]")
            return
        box, amount = parts
        try:
            amount = int(amount)
        except Exception:
            console.print("[red]Amount must be an integer.[/red]")
            return
        
        try:
            result = self.client.add_to_balance(box, amount)
        except Exception as e:
            console.print(f"[red]Error adding to balance: {e}[/red]")
            return
        console.print(f"Added {amount} to {box}. New balance: {result['balance']}")

    def do_spend(self, arg):
        """Spend from a balance. Usage: spend <boxname> <amount> [--cash]"""
        parts = arg.strip().split()
        if len(parts) < 2:
            console.print("[red]Usage: spend <boxname> <amount> [--cash][/red]")
            return
        
        boxname = parts[0]
        try:
            amount = int(parts[1])
        except ValueError:
            console.print("[red]Amount must be an integer[/red]")
            return
        
        use_credit = True  # default behavior
        if len(parts) > 2 and parts[2] == "--cash":
            use_credit = False
        
        try:
            result = self.client.spend(boxname, amount, use_credit)
            console.print(f"[green]Spent {amount} from '{boxname}'[/green]")
            if use_credit:
                console.print(f"[blue]Credit-spent balance: {result['credit-spent']}[/blue]")
            console.print(f"New balance: {result['balance']}")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
            return

    def do_transfer(self, arg):
        "Transfer amount from one box to another. Usage: transfer <from> <to> <amount>"
        parts = arg.strip().split()
        if len(parts) != 3:
            console.print("[red]Usage: transfer <from> <to> <amount>[/red]")
            return
        from_box, to_box, amount = parts
        try:
            amount = int(amount)
        except Exception:
            console.print("[red]Amount must be an integer.[/red]")
            return
        if not hasattr(self.client, 'transfer_between_balances'):
            console.print("[red]Transfer not supported by this client.[/red]")
            return
        
        try:
            result = self.client.transfer_between_balances(from_box, to_box, amount)
        except Exception as e:
            console.print(f"[red]Error transferring: {e}[/red]")
            return
        console.print(
            f"Transferred {amount} from {from_box} to {to_box}. "
            f"New balances: {from_box}={result['from_box']}, {to_box}={result['to_box']}."
        )

    def do_new_box(self, arg):
        "Create a new box. Usage: new_box <box>"
        box = arg.strip()
        if not box:
            console.print("[red]Usage: new_box <box>[/red]")
            return
        try:
            self.client.new_box(box)   
        except Exception as e:
            console.print(f"[red]Error creating box '{box}': {e}[/red]")
            return
        # if we reach here, it means the box was created successfully
        console.print(f"Created new box '{box}'")

    def do_remove_box(self, arg):
        "Remove a box. Usage: remove_box <box>"
        box = arg.strip()
        if not box:
            console.print("[red]Usage: remove_box <box>[/red]")
            return
        try:
            self.client.remove_box(box)
        except Exception as e:
            console.print(f"[red]Error removing box '{box}': {e}[/red]")
            return
        # if we reach here, it means the box was removed successfully
        console.print(f"Removed box '{box}'")

    def do_rename_box(self, arg):
        "Rename a box. Usage: rename_box <old> <new>"
        parts = arg.strip().split()
        if len(parts) != 2:
            console.print("[red]Usage: rename_box <old> <new>[/red]")
            return
        old_name, new_name = parts
        try:
            self.client.rename_box(old_name, new_name)
        except Exception as e:
            console.print(f"[red]Error renaming box '{old_name}' to '{new_name}': {e}[/red]")
            return
        console.print(f"Renamed box '{old_name}' to '{new_name}'")
    
    def do_set_target(self, arg):
        "Set a target for a box. Usage: set_target <box> <goal> <due> (due format: YYYY-MM)"
        parts = arg.strip().split()
        if len(parts) != 3:
            console.print("[red]Usage: set_target <box> <goal> <due>[/red]")
            return
        box, goal, due = parts
        
        # validate box exists
        if box not in self.client.list_balances():
            console.print(f"[red]Box '{box}' does not exist.[/red]")
            return
        
        # validate goal is an integer
        try:
            goal = int(goal)
        except Exception:
            console.print("[red]Goal must be an integer.[/red]")
            return
        
        # validate due format
        pattern = r"^\d{4}-\d{2}$"
        if not re.match(pattern, due):
            console.print("[red]Due date must be in YYYY-MM format.[/red]")
            return
        
        try:
            result = self.client.set_target(box, goal, due)
        except Exception as e:
            console.print(f"[red]Error setting target: {e}[/red]")
            return
        
        console.print(f"Set target for {box}: {goal} by {due}. Result: {result}")

    def do_remove_target(self, arg):
        "Remove a target for a box. Usage: remove_target <box>"
        box = arg.strip()
        if not box:
            console.print("[red]Usage: remove_target <box>[/red]")
            return
        try:
            self.client.remove_target(box)
        except Exception as e:
            console.print(f"[red]Error removing target for box '{box}': {e}[/red]")
            return
        console.print(f"Removed target for box '{box}'")
    
    def do_set_recurring(self, arg):
        "Set a recurring deposit for a box. Usage: set_recurring <box> <monthly> <target>"
        parts = arg.strip().split()
        if len(parts) != 3:
            console.print("[red]Usage: set_recurring <box> <monthly> <target>[/red]")
            return
        box, monthly, target = parts
        
        # validate box exists
        if box not in self.client.list_balances():
            console.print(f"[red]Box '{box}' does not exist.[/red]")
            return
        
        # validate monthly and target are integers
        try:
            monthly = int(monthly)
            target = int(target)
        except Exception:
            console.print("[red]Monthly and target must be integers.[/red]")
            return
        
        try:
            result = self.client.set_recurring(box, monthly, target)
        except Exception as e:
            console.print(f"[red]Error setting recurring: {e}[/red]")
            return
        console.print(f"Set recurring for {box}: {monthly} monthly towards {target}")
    
    def do_remove_recurring(self, arg):
        "Remove a recurring deposit for a box. Usage: remove_recurring <box>"
        box = arg.strip()
        if not box:
            console.print("[red]Usage: remove_recurring <box>[/red]")
            return
        try:
            self.client.remove_recurring(box)
        except Exception as e:
            console.print(f"[red]Error removing recurring for box '{box}': {e}[/red]")
            return
        # if we reach here, it means the recurring was removed successfully
        console.print(f"Removed recurring for box '{box}'")

    def do_new_loan(self, arg):
        "Create a new loan. Usage: new_loan <amount> <due>"
        parts = arg.strip().split()
        if len(parts) != 2:
            console.print("[red]Usage: new_loan <amount> <due>[/red]")
            return
        amount, due = parts
        try:
            amount = int(amount)
        except Exception:
            console.print("[red]Amount must be an integer.[/red]")
            return
        
        try:
            result = self.client.new_loan(amount, due)
        except Exception as e:
            console.print(f"[red]Error creating loan: {e}[/red]")
            return
        console.print(f"Created new loan of {amount} due {due}. Result: {result}")

    def do_create_db(self, arg):
        "Create a new database. Usage: create_db"
        try:
            result = self.client.create_db(self.db_location)
        except Exception as e:
            console.print(f"[red]Error creating database: {e}[/red]")
            return
        console.print(f"Created new database at {self.db_location}. Result: {result}")

    def do_export_json(self, arg):
        "Export database to JSON file. Usage: export_json <to-file>"
        args = arg.strip().split()
        to_file = args[0] if args else None
        try:
            data = self.client.export_json()
            if to_file:
                with open(to_file, 'w') as fh:
                    json.dump(data, fh, indent=4)
            else:
                console.print(json.dumps(data, indent=4))
        except Exception as e:
            console.print(f"[red]Error exporting: {e}[/red]")
        console.print(f"Exported database to {to_file if to_file else 'stdout'}.")

    def do_import_json(self, arg):
        "Import database from JSON file. Usage: import_json <src-file>"
        src_file = arg.strip()
        if not src_file:
            console.print("[red]Usage: import_json <src-file>[/red]")
            return
        
        # If file is missing, issue an error message
        if not os.path.isfile(src_file):
            console.print(f"[red]File not found:[/red] {src_file}")
            return

        with open(src_file, 'r') as f:
            data = json.load(f)
        if hasattr(self.client, 'import_json'):
            result = self.client.import_json(data)
        elif hasattr(self.client, 'manager') and hasattr(self.client.manager, 'from_json'):
            # fallback for local client
            self.client.manager.from_json(self.client.manager.db_dir, data)
            result = {"status": "imported"}
        else:
            console.print("[red]Import not supported by this client.[/red]")
            return
        console.print(f"Imported database from {src_file}. Result: {result}")
    
    def do_plan_deposits(self, arg):
        "Plan deposit suggestions. Usage: plan_deposits [--skip <boxes>] [--not-monthly] [--scale <amount>]"
        parts = arg.strip().split()
        
        # Default values
        skip = ""
        is_monthly = True
        amount_to_use = 0
        
        # Parse arguments
        i = 0
        while i < len(parts):
            if parts[i] == "--skip" and i + 1 < len(parts):
                skip = parts[i + 1]
                i += 2
            elif parts[i] == "--not-monthly":
                is_monthly = False
                i += 1
            elif parts[i] == "--scale" and i + 1 < len(parts):
                try:
                    amount_to_use = int(parts[i + 1])
                except ValueError:
                    console.print("[red]Amount must be an integer.[/red]")
                    return
                i += 2
            else:
                console.print("[red]Usage: plan_deposits [--skip <boxes>] [--not-monthly] [--scale <amount>][/red]")
                console.print("[yellow]  --skip: comma-separated list of boxes to skip[/yellow]")
                console.print("[yellow]  --not-monthly: treat as additional deposit (not regular monthly)[/yellow]")
                console.print("[yellow]  --scale: scale suggestions to this total amount[/yellow]")
                return
        
        try:
            plan = self.client.plan_deposits(skip=skip, is_monthly=is_monthly, amount_to_use=amount_to_use)
        except Exception as e:
            console.print(f"[red]Error planning deposits: {e}[/red]")
            return
        
        if not plan:
            console.print("[yellow]No deposit suggestions generated.[/yellow]")
            return
        
        # Display suggestions in a table
        table = Table(title="Deposit Suggestions")
        table.add_column("Box", style="cyan")
        table.add_column("Suggested Amount", style="magenta", justify="right")
        
        total_suggested = 0
        for box, amount in plan.items():
            amount = int(amount)
            table.add_row(box, str(amount))
            total_suggested += amount
        
        console.print(table)
        console.print(f"\n[bold]Total suggested: {total_suggested}[/bold]")
        
        if amount_to_use > 0:
            console.print(f"[blue]Scaled to target amount: {amount_to_use}[/blue]")
    
    def do_plan_and_apply_deposits(self, arg):
        "Plan and apply deposit suggestions. Usage: plan_and_apply_deposits [--skip <boxes>] [--not-monthly] [--scale <amount>]"
        parts = arg.strip().split()
        
        # Default values
        skip = ""
        is_monthly = True
        amount_to_use = 0
        
        # Parse arguments (same logic as plan_deposits)
        i = 0
        while i < len(parts):
            if parts[i] == "--skip" and i + 1 < len(parts):
                skip = parts[i + 1]
                i += 2
            elif parts[i] == "--not-monthly":
                is_monthly = False
                i += 1
            elif parts[i] == "--scale" and i + 1 < len(parts):
                try:
                    amount_to_use = int(parts[i + 1])
                except ValueError:
                    console.print("[red]Amount must be an integer.[/red]")
                    return
                i += 2
            else:
                console.print("[red]Usage: plan_and_apply_deposits [--skip <boxes>] [--not-monthly] [--scale <amount>][/red]")
                console.print("[yellow]  --skip: comma-separated list of boxes to skip[/yellow]")
                console.print("[yellow]  --not-monthly: treat as additional deposit (not regular monthly)[/yellow]")
                console.print("[yellow]  --scale: scale suggestions to this total amount[/yellow]")
                return
        
        try:
            plan = self.client.plan_and_apply(skip=skip, is_monthly=is_monthly, amount_to_use=amount_to_use)
        except Exception as e:
            console.print(f"[red]Error applying deposit suggestions: {e}[/red]")
            return

        if not plan:
            console.print("[yellow]No deposit suggestions applied.[/yellow]")
            return

        table = Table(title="Applied Deposits")
        table.add_column("Box", style="cyan")
        table.add_column("Amount", style="magenta", justify="right")

        total_applied = 0
        for box, amount in plan.items():
            amount = int(amount)
            table.add_row(box, str(amount))
            total_applied += amount

        console.print(table)
        console.print(f"\n[bold]Total applied: {total_applied}[/bold]")
    
    def do_new_instalment(self, arg):
        "Create a new instalment balance. Usage: new_instalment <instalment_name> <from_balance> <num_instalments> <monthly_payment>"
        parts = arg.strip().split()
        if len(parts) != 4:
            console.print("[red]Usage: new_instalment <instalment_name> <from_balance> <num_instalments> <monthly_payment>[/red]")
            return
        instalment_name, from_balance, num_instalments, monthly_payment = parts
        
        # validate num_instalments and monthly_payment are integers
        try:
            num_instalments = int(num_instalments)
            monthly_payment = int(monthly_payment)
        except Exception:
            console.print("[red]num_instalments and monthly_payment must be integers.[/red]")
            return
        
        try:
            self.client.new_instalment(instalment_name, from_balance, num_instalments, monthly_payment)
        except Exception as e:
            console.print(f"[red]Error creating instalment: {e}[/red]")
            return
        console.print(f"Created new instalment '{instalment_name}' from '{from_balance}' with {num_instalments} instalments of {monthly_payment} each.")

    def do_undo(self, arg):
        "Undo the last n unrecorded actions. Usage: undo [n] (default n=1)"
        parts = arg.strip().split()
        n = 1
        if parts:
            if len(parts) != 1:
                console.print("[red]Usage: undo [n][/red]")
                return
            try:
                n = int(parts[0])
            except ValueError:
                console.print("[red]n must be an integer.[/red]")
                return
        try:
            undone = self.client.undo(n)
        except Exception as e:
            console.print(f"[red]Error undoing: {e}[/red]")
            return
        for entry in undone:
            display = entry.get("display", entry.get("op", "?"))
            console.print(f"[yellow]Undone:[/yellow] {display}")

    def do_record(self, arg):
        "Commit DB changes as a checkpoint. Usage: record [-m MESSAGE]"
        try:
            parts = shlex.split(arg)
        except ValueError as e:
            console.print(f"[red]Error parsing arguments: {e}[/red]")
            return
        message = None
        i = 0
        while i < len(parts):
            if parts[i] in ("-m", "--message"):
                if i + 1 >= len(parts):
                    console.print("[red]Usage: record [-m MESSAGE][/red]")
                    return
                message = parts[i + 1]
                i += 2
            else:
                console.print("[red]Usage: record [-m MESSAGE][/red]")
                return
        try:
            result = self.client.record(message)
        except Exception as e:
            console.print(f"[red]Error recording: {e}[/red]")
            return
        if not result.get("committed"):
            console.print(f"[yellow]{result.get('detail', 'Nothing to record')}[/yellow]")
            return
        commit_message = result.get("message", "")
        console.print("[green]Recorded checkpoint:[/green]")
        for line in commit_message.splitlines() or [commit_message]:
            console.print(f"  {line}")

    def do_status(self, arg):
        "Show unrecorded changes since last record. Usage: status [--raw]"
        parts = arg.strip().split()
        raw = False
        for part in parts:
            if part == "--raw":
                raw = True
            else:
                console.print("[red]Usage: status [--raw][/red]")
                return
        try:
            st = self.client.status(raw=raw)
        except Exception as e:
            console.print(f"[red]Error fetching status: {e}[/red]")
            return

        displays = st.get("displays") or []
        if displays:
            console.print("[bold]Unrecorded changes:[/bold]")
            for line in displays:
                console.print(f"- {line}")
        elif st.get("hand_edited"):
            console.print(
                "[yellow]Working tree has uncommitted edits, but the journal is empty "
                "(files may have been hand-edited).[/yellow]"
            )
            if raw:
                diff = st.get("diff") or ""
                if diff.strip():
                    console.print(diff)
                else:
                    console.print("[dim](no diff output)[/dim]")
            else:
                console.print("[dim]Use status --raw to see git diff.[/dim]")
        else:
            console.print("[green]No unrecorded changes.[/green]")

    def do_changes(self, arg):
        "Alias for status. Usage: changes [--raw]"
        return self.do_status(arg)

def parse_args():
    parser = argparse.ArgumentParser(description="Interactive Budget CLI")
    parser.add_argument("--db-path", type=str, required=True, help="Path to database (used for both local and remote)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--local", action="store_true", help="Use local DB (direct access)")
    group.add_argument("--remote", type=str, metavar="URL", help="Use remote REST API at given URL")

    return parser.parse_args()


def main():
    args = parse_args()

    if args.local:
        client = LocalBudgetManagerClient(db_dir=args.db_path)
    elif args.remote:
        client = RemoteBudgetManagerClient(rest_api_url=args.remote, db_path=args.db_path)
    else:
        console.print("[bold red]Error:[/bold red] Either --local or --remote must be specified.")
        sys.exit(1)

    shell = BudgetShell(client)
    
    # Display a proper welcome message with Rich formatting
    console.print("[bold green]Welcome to Budget CLI[/bold green]. Type 'help' or '?' to list commands.")
    
    if args.local:
        console.print(f"[blue]Using local database:[/blue] {args.db_path}")
    elif args.remote:
        console.print(f"[blue]Using remote API:[/blue] {args.remote}")
        console.print(f"[blue]Database path:[/blue] {args.db_path}")
    
    console.print()  # Add a blank line for better spacing
    
    shell.cmdloop()
    
    
        

if __name__ == "__main__":
    main()
