"""Replay monthly cash flow and capped savings allocations, without GET writes.

Past allocations are recalculated when source income, expenses or goals change.
The pig is a separate envelope, never an expense or an extra income.
"""
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select, func, extract
from app.helpers import month_bounds
from app.models.savings import OpeningBalance, SavingsGoal
from app.models.planning import IncomeEntry


def cents(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def balance_snapshot(db, ledger, month, include_history=False):
    _, end = month_bounds(month)
    scope = f"group:{ledger.group.id}" if ledger.group else f"user:{ledger.user.id}"
    opening = db.get(OpeningBalance, scope)
    lower = month_bounds(opening.month)[0] if opening else None
    incomes, expenses = {}, {}
    I, E = ledger.income, ledger.expense
    condition = [ledger.filter(I), I.month <= month]
    if opening:
        condition.append(I.month >= opening.month)
    for key, value in db.execute(select(I.month, func.sum(I.amount)).where(*condition).group_by(I.month)):
        incomes[key] = cents(value)
    for model, column, filters, target in [
        (IncomeEntry, IncomeEntry.income_date, [IncomeEntry.scope == scope], incomes),
        (E, E.expense_date, [ledger.filter(E)], expenses),
    ]:
        filters.append(column < end)
        if lower:
            filters.append(column >= lower)
        year, mon = extract("year", column), extract("month", column)
        for y, m, value in db.execute(select(year, mon, func.sum(model.amount)).where(*filters).group_by(year, mon)):
            key = f"{int(y):04d}-{int(m):02d}"
            target[key] = target.get(key, Decimal(0)) + cents(value)
    goals = {r.month: cents(r.amount) for r in db.scalars(select(SavingsGoal).where(
        SavingsGoal.scope == scope, SavingsGoal.month <= month,
        *([SavingsGoal.month >= opening.month] if opening else [])))}
    keys = sorted(set(incomes) | set(expenses) | set(goals) | {month})
    started = not opening or month >= opening.month
    cash = cents(opening.amount) if opening and started else Decimal(0)
    pig = Decimal(0)
    history, selected = [], None
    for key in keys:
        if opening and key < opening.month:
            continue
        before = cash
        available = cash + incomes.get(key, Decimal(0)) - expenses.get(key, Decimal(0))
        saved = min(goals.get(key, Decimal(0)), max(available, Decimal(0)))
        cash = available - saved
        pig += saved
        row = dict(month=key, opening_balance=float(before), income=float(incomes.get(key, 0)),
            expense=float(expenses.get(key, 0)), goal=float(goals.get(key, 0)),
            saved=float(saved), available_balance=float(cash), piggy_total=float(pig))
        history.append(row)
        if key == month:
            selected = row
    selected = selected or dict(opening_balance=0, saved=0, available_balance=0)
    result = dict(available_balance=selected["available_balance"], carry_in=selected["opening_balance"],
        saved_this_month=selected["saved"], piggy_total=float(pig),
        saved_this_year=float(sum(cents(r["saved"]) for r in history if r["month"][:4] == month[:4])),
        balance_started=started, opening_balance={"month": opening.month, "amount": opening.amount} if opening else None,
        can_edit_opening_balance=not ledger.group or ledger.group.owner_id == ledger.user.id,
        balance_month=month)
    if include_history:
        result["history"] = history
    return result
