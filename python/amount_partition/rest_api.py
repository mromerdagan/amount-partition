from fastapi import FastAPI, HTTPException, Body, Query
from typing import Dict, Optional
from amount_partition.api import BudgetManagerApi
from amount_partition.client.local_budget_client import LocalBudgetManagerClient
from amount_partition.models import Balance, Target, PeriodicDeposit
from amount_partition.schemas import (
    BalanceResponse, NewInstalmentRequest, PlanAndApplyRequest, PlanDepositsRequest, TargetResponse, PeriodicDepositResponse, DepositRequest, SetTargetRequest, RemoveTargetRequest, SetRecurringRequest, RemoveRecurringRequest, WithdrawRequest, SpendRequest, AddToBalanceRequest, TransferRequest, NewBoxRequest, RemoveBoxRequest, RenameBoxRequest, NewLoanRequest, CreateDbRequest
)

app = FastAPI()

def get_manager(db_dir: str) -> BudgetManagerApi:
    return BudgetManagerApi.from_storage(db_dir)

def get_client(db_dir: str) -> LocalBudgetManagerClient:
    """Local client so mutating REST calls journal next to the DB files."""
    return LocalBudgetManagerClient(db_dir)

@app.get("/list_balances")
def list_balances(db_dir: str = "."):
    try:
        manager = get_manager(db_dir)
        return manager.list_balances()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/balances", response_model=Dict[str, BalanceResponse])
def get_balances(db_dir: str = "."):
    """ Return balances as a dictionary of BalanceResponse """
    try:
        manager = get_manager(db_dir)
        balances: dict[str, Balance] = manager.balances
        return {name: balance.to_balance_response() for name, balance in balances.items()}

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/targets", response_model=Dict[str, TargetResponse])
def get_targets(db_dir: str = "."):
    """ Return a dictionary of TargetResponse for each target """
    try:
        manager = get_manager(db_dir)
        targets: dict[str, Target] = manager.get_targets()
        return {
            name: target.to_target_response(name=name) 
            for name, target in targets.items()
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/recurring", response_model=Dict[str, PeriodicDepositResponse])
def get_recurring(db_dir: str = "."):
    """ Return a dictionary of PeriodicDeposit for each recurring deposit """
    try:
        manager = get_manager(db_dir)
        recurring: dict[str, PeriodicDeposit] = manager.get_recurring()
        return {
            name: periodic.to_periodic_deposit_response(name=name) 
            for name, periodic in recurring.items()
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/deposit")
def deposit(req: DepositRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).deposit(req.amount, monthly=req.monthly)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/withdraw")
def withdraw(req: WithdrawRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).withdraw(req.amount)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/add_to_balance")
def add_to_balance(req: AddToBalanceRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).add_to_balance(req.boxname, req.amount)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/spend")
def spend(req: SpendRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).spend(req.boxname, req.amount, req.use_credit)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/transfer_between_balances")
def transfer_between_balances(req: TransferRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).transfer_between_balances(req.from_box, req.to_box, req.amount)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/new_box")
def new_box(req: NewBoxRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).new_box(req.boxname)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/remove_box")
def remove_box(req: RemoveBoxRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).remove_box(req.boxname)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/rename_box")
def rename_box(req: RenameBoxRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).rename_box(req.old_name, req.new_name)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/set_target")
def set_target(req: SetTargetRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).set_target(req.boxname, req.goal, req.due)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/remove_target")
def remove_target(req: RemoveTargetRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).remove_target(req.name)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/set_recurring")
def set_recurring(req: SetRecurringRequest, db_dir: str = "."):
    """ Set a recurring deposit for a specific balance. """
    try:
        return get_client(db_dir).set_recurring(req.boxname, req.monthly, req.target)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/remove_recurring")
def remove_recurring(req: RemoveRecurringRequest, db_dir: str = "."):
    """ Remove a recurring deposit for a specific balance. """
    try:
        return get_client(db_dir).remove_recurring(req.boxname)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/new_loan")
def new_loan(req: NewLoanRequest, db_dir: str = "."):
    try:
        return get_client(db_dir).new_loan(req.amount, req.due)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/create_db")
def create_db(req: CreateDbRequest = Body(...)):
    try:
        BudgetManagerApi.create_db(req.location)
    except FileExistsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create DB: {e}")
    return {"status": "created", "location": req.location}

# Export database as JSON
@app.get("/export_json")
def export_json(db_dir: str = "."):
    try:
        manager = get_manager(db_dir)
        return manager.to_json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# Import database from JSON
@app.post("/import_json")
async def import_json(db_dir: str = ".", data: dict = Body(...)):
    try:
        return get_client(db_dir).import_json(data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to import JSON: {e}")

@app.post("/plan_deposits")
def plan_deposits(req: PlanDepositsRequest = Body(...), db_dir: str = "."):
    """
    Compute a deposits plan and return it (no state changes).
    Response shape:
    {
      "status": "ok",
      "plan": { "<box>": <amount>, ... },
      "total": <sum of amounts>
    }
    """
    try:
        manager = get_manager(db_dir)
        plan = manager.plan_deposits(
            skip=req.skip,
            is_monthly=req.is_monthly,
            amount_to_use=req.amount_to_use,
        )
        return {"status": "ok", "plan": plan, "total": sum(plan.values())}
    except Exception as e:
        # Keep consistent with your other endpoints that treat manager errors as 400
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/plan_and_apply")
def plan_and_apply(req: PlanAndApplyRequest = Body(...), db_dir: str = "."):
    """
    Compute a deposits plan, apply it to balances, persist, and return the applied plan.
    Response shape:
    {
      "status": "applied",
      "plan": { "<box>": <amount>, ... },
      "total": <sum of amounts>
    }
    """
    try:
        plan = get_client(db_dir).plan_and_apply(
            is_monthly=req.is_monthly,
            skip=req.skip,
            amount_to_use=req.amount_to_use,
        )
        return {"status": "applied", "plan": plan, "total": sum(plan.values())}
    except ValueError as e:
        # e.g., insufficient 'free' funds, stale state, etc.
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to plan/apply deposits: {e}")

@app.post("/new_instalment")
def new_instalment(req: NewInstalmentRequest = Body(...), db_dir: str = "."):
    try:
        return get_client(db_dir).new_instalment(
            req.instalment_name, req.from_balance, req.num_instalments, req.monthly_payment
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/undo")
def undo(n: int = Query(1, ge=1), db_dir: str = "."):
    """Undo the last n journaled mutations (server-side journal next to DB files)."""
    try:
        undone = get_client(db_dir).undo(n)
        return {
            "status": "ok",
            "undone": undone,
            "displays": [entry.get("display", "") for entry in undone],
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/record")
def record(message: Optional[str] = Query(None), db_dir: str = "."):
    """Commit tracked DB files and clear the server-side journal."""
    try:
        return get_client(db_dir).record(message)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/status")
def status(raw: bool = Query(False), db_dir: str = "."):
    """Unrecorded journal bullets / dirty state since last record."""
    try:
        return get_client(db_dir).status(raw=raw)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
