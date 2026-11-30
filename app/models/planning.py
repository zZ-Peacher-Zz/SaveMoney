from datetime import date
from sqlalchemy import Date, Float, Integer, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class IncomeEntry(Base):
    __tablename__ = "income_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[int] = mapped_column(Integer)
    income_date: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(50))
    amount: Mapped[float] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CategoryBudget(Base):
    __tablename__ = "category_budgets"
    scope: Mapped[str] = mapped_column(String(40), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    category: Mapped[str] = mapped_column(String(50), primary_key=True)
    amount: Mapped[float] = mapped_column(Float)


class RecurringExpense(Base):
    __tablename__ = "recurring_expenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(50))
    amount: Mapped[float] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    day: Mapped[int] = mapped_column(Integer)
    start_month: Mapped[str] = mapped_column(String(7))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class RecurringPayment(Base):
    __tablename__ = "recurring_payments"
    rule_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    expense_id: Mapped[int] = mapped_column(Integer)
