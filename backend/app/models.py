"""Database tables. Each class is one table, and each attribute is one column."""

from datetime import date, time
from enum import StrEnum

from sqlmodel import JSON, Column, Field, Relationship, SQLModel


class Role(StrEnum):
    barista = "barista"
    cashier = "cashier"
    kitchen = "kitchen"
    shift_lead = "shift_lead"


class Employee(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    roles: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    max_weekly_hours: float

    availability: list["Availability"] = Relationship(cascade_delete=True)
    time_off: list["TimeOff"] = Relationship(cascade_delete=True)
    shifts: list["Shift"] = Relationship(back_populates="employee")


class Availability(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    employee_id: int | None = Field(default=None, foreign_key="employee.id", index=True)
    weekday: int
    start_time: time
    end_time: time


class TimeOff(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    employee_id: int | None = Field(default=None, foreign_key="employee.id", index=True)
    start_date: date
    end_date: date


class Shift(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    day: date = Field(index=True)
    start_time: time
    end_time: time
    role: str
    employee_id: int | None = Field(default=None, foreign_key="employee.id", index=True)
    pinned: bool = False  # True when the manager chose this person by hand

    employee: Employee | None = Relationship(back_populates="shifts")
