from calendar import monthrange
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select, func, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies import Ledger, current_ledger
from app.helpers import month_bounds
from app.models.planning import IncomeEntry, CategoryBudget, RecurringExpense, RecurringPayment
from app.models.user import User
from app.schemas.finance import ExpensePayload, IncomePayload
from app.routers.months import savings_scope, get_summary

router = APIRouter(prefix="/api/finance")


class EntryPayload(ExpensePayload):
    # Reuse the validated category as the income source in this API.
    pass


class RecurringPayload(ExpensePayload):
    day: int = Field(ge=1, le=31)
    active: bool = True


def owned(db, model, item_id, ledger, lock=False):
    query = select(model).where(model.id == item_id, model.scope == savings_scope(ledger))
    item = db.scalar(query.with_for_update() if lock else query)
    if not item:
        raise HTTPException(404, "Không tìm thấy dữ liệu trong sổ này.")
    if not ledger.can_edit(item):
        raise HTTPException(403, "Chỉ người tạo hoặc chủ nhóm được chỉnh sửa.")
    return item


@router.get("/months/{month}/incomes")
def incomes(month: str, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    start, end = month_bounds(month)
    entries = db.scalars(select(IncomeEntry).where(IncomeEntry.scope == savings_scope(ledger),
        IncomeEntry.income_date >= start, IncomeEntry.income_date < end).order_by(IncomeEntry.income_date.desc(), IncomeEntry.id.desc())).all()
    result = []
    for item in entries:
        author = db.get(User, item.user_id)
        result.append(dict(id=item.id, legacy=False, date=item.income_date.isoformat(), source=item.source,
            amount=item.amount, note=item.note, username=author.username if author else "", can_edit=bool(ledger.can_edit(item))))
    for item in db.scalars(select(ledger.income).where(ledger.filter(ledger.income), ledger.income.month == month)):
        if not item.amount:
            continue
        author = db.get(User, item.user_id)
        result.append(dict(id=item.id, legacy=True, date=start.isoformat(), source="Thu nhập cũ", amount=item.amount,
            note="Tổng thu nhập đã nhập trước khi có lịch sử từng khoản.", username=author.username if author else "", can_edit=bool(ledger.can_edit(item))))
    return sorted(result, key=lambda row: row["date"], reverse=True)


@router.post("/incomes", status_code=201)
def add_income(payload: EntryPayload, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    item = IncomeEntry(scope=savings_scope(ledger), user_id=ledger.user.id, income_date=payload.expense_date,
        source=payload.category, amount=payload.amount, note=payload.note)
    db.add(item)
    db.commit()
    return {"id": item.id}


@router.put("/incomes/{item_id}")
def edit_income(item_id: int, payload: EntryPayload, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    item = owned(db, IncomeEntry, item_id, ledger)
    item.income_date, item.source, item.amount, item.note = payload.expense_date, payload.category, payload.amount, payload.note
    db.commit()
    return {"id": item.id}


@router.delete("/incomes/{item_id}", status_code=204)
def remove_income(item_id: int, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    db.delete(owned(db, IncomeEntry, item_id, ledger))
    db.commit()


@router.put("/legacy-incomes/{item_id}")
def legacy_income(item_id: int, payload: IncomePayload, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    item = db.scalar(select(ledger.income).where(ledger.income.id == item_id, ledger.filter(ledger.income)))
    if not item:
        raise HTTPException(404, "Không tìm thấy thu nhập.")
    if not ledger.can_edit(item):
        raise HTTPException(403, "Không có quyền sửa khoản thu nhập này.")
    item.amount = payload.amount
    db.commit()
    return {"id": item.id}


@router.get("/months/{month}/budgets")
def budgets(month: str, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    start, end = month_bounds(month)
    E = ledger.expense
    spent = dict(db.execute(select(E.category, func.sum(E.amount)).where(ledger.filter(E), E.expense_date >= start,
        E.expense_date < end).group_by(E.category)).all())
    rows = db.scalars(select(CategoryBudget).where(CategoryBudget.scope == savings_scope(ledger), CategoryBudget.month == month).order_by(CategoryBudget.category)).all()
    return {"can_edit": not ledger.group or ledger.group.owner_id == ledger.user.id,
        "items": [dict(category=r.category, amount=r.amount, spent=spent.get(r.category, 0)) for r in rows]}


@router.put("/months/{month}/budgets")
def save_budget(month: str, payload: ExpensePayload, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    month_bounds(month)
    if ledger.group and ledger.group.owner_id != ledger.user.id:
        raise HTTPException(403, "Chỉ chủ nhóm được đặt ngân sách chung.")
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    statement = insert(CategoryBudget).values(scope=savings_scope(ledger), month=month, category=payload.category, amount=payload.amount)
    db.execute(statement.on_conflict_do_update(index_elements=["scope", "month", "category"], set_={"amount": payload.amount}))
    db.commit()
    return {"category": payload.category}


@router.delete("/months/{month}/budgets/{category}", status_code=204)
def remove_budget(month: str, category: str, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    month_bounds(month)
    if ledger.group and ledger.group.owner_id != ledger.user.id:
        raise HTTPException(403, "Chỉ chủ nhóm được xóa ngân sách chung.")
    row = db.get(CategoryBudget, (savings_scope(ledger), month, category))
    if row:
        db.delete(row)
        db.commit()


@router.get("/months/{month}/recurring")
def recurring(month: str, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    start, _ = month_bounds(month)
    rows = db.scalars(select(RecurringExpense).where(RecurringExpense.scope == savings_scope(ledger),
        RecurringExpense.start_month <= month).order_by(RecurringExpense.day, RecurringExpense.id)).all()
    result = []
    for r in rows:
        payment = db.get(RecurringPayment, (r.id, month))
        paid = payment is not None and db.scalar(select(ledger.expense.id).where(
            ledger.expense.id == payment.expense_id, ledger.filter(ledger.expense))) is not None
        result.append(dict(id=r.id, category=r.category, amount=r.amount, note=r.note, day=r.day,
            start_month=r.start_month, active=r.active, paid=paid, can_edit=bool(ledger.can_edit(r)),
            due_date=date(start.year, start.month, min(r.day, monthrange(start.year, start.month)[1])).isoformat()))
    return result


@router.post("/recurring", status_code=201)
def add_recurring(payload: RecurringPayload, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    item = RecurringExpense(scope=savings_scope(ledger), user_id=ledger.user.id, category=payload.category,
        amount=payload.amount, note=payload.note, day=payload.day, start_month=payload.expense_date.strftime("%Y-%m"), active=payload.active)
    db.add(item)
    db.commit()
    return {"id": item.id}


@router.put("/recurring/{item_id}")
def edit_recurring(item_id: int, payload: RecurringPayload, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    item = owned(db, RecurringExpense, item_id, ledger)
    item.category, item.amount, item.note, item.day, item.active = payload.category, payload.amount, payload.note, payload.day, payload.active
    db.commit()
    return {"id": item.id}


@router.delete("/recurring/{item_id}", status_code=204)
def delete_recurring(item_id: int, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    item = owned(db, RecurringExpense, item_id, ledger)
    db.execute(delete(RecurringPayment).where(RecurringPayment.rule_id == item.id))
    db.delete(item)
    db.commit()


@router.post("/months/{month}/recurring/{item_id}/pay", status_code=201)
def pay_recurring(month: str, item_id: int, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    start, _ = month_bounds(month)
    rule = owned(db, RecurringExpense, item_id, ledger, lock=True)
    if not rule.active or month < rule.start_month:
        raise HTTPException(400, "Khoản định kỳ chưa hoạt động trong tháng này.")
    payment = db.get(RecurringPayment, (rule.id, month))
    if payment and db.scalar(select(ledger.expense.id).where(ledger.expense.id == payment.expense_id, ledger.filter(ledger.expense))):
        raise HTTPException(409, "Tháng này đã ghi nhận thanh toán.")
    values = dict(ledger.values, user_id=rule.user_id)
    expense = ledger.expense(**values, expense_date=date(start.year, start.month, min(rule.day, monthrange(start.year, start.month)[1])),
        category=rule.category, amount=rule.amount, note=rule.note)
    db.add(expense)
    db.flush()
    if payment:
        payment.expense_id = expense.id
    else:
        db.add(RecurringPayment(rule_id=rule.id, month=month, expense_id=expense.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Tháng này đã ghi nhận thanh toán.") from None
    return {"expense_id": expense.id}


@router.get("/months/{month}/comparison")
def comparison(month: str, compare: str | None = None, db: Session = Depends(get_db), ledger: Ledger = Depends(current_ledger)):
    start, _ = month_bounds(month)
    if compare is None:
        compare = f"{start.year - 1}-12" if start.month == 1 else f"{start.year}-{start.month - 1:02d}"
    previous = get_summary(compare, db, ledger)
    current = get_summary(month, db, ledger)
    categories = sorted({r["category"] for r in current["categories"] + previous["categories"]})
    a, b = ({r["category"]: r["amount"] for r in s["categories"]} for s in (current, previous))
    return {"current": current, "previous": previous, "categories": [dict(category=c, current=a.get(c, 0), previous=b.get(c, 0)) for c in categories]}
