"""The web API. Each function below answers one kind of request from the React app."""

import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select

from .db import create_tables, get_session
from .models import Availability, Employee, Shift, TimeOff
from .schemas import AssignIn, EmployeeIn, EmployeeOut, ShiftIn, ShiftOut, WeekOut
from .week import fill_week, read_week


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    yield


app = FastAPI(title="Conflux", lifespan=lifespan)

# Browsers block a page from calling an API on another address unless the API allows it.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("FRONTEND_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

Db = Annotated[Session, Depends(get_session)]


def _find(db: Session, table, row_id: int):
    row = db.get(table, row_id)
    if row is None:
        raise HTTPException(404, f"{table.__name__} {row_id} not found")
    return row


def _fill_employee(person: Employee, data: EmployeeIn) -> Employee:
    person.name = data.name
    person.roles = [role.value for role in data.roles]
    person.max_weekly_hours = data.max_weekly_hours
    person.availability = [
        Availability(weekday=item.weekday, start_time=item.start_time, end_time=item.end_time)
        for item in data.availability
    ]
    person.time_off = [TimeOff(start_date=item.start_date, end_date=item.end_date) for item in data.time_off]
    return person


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/employees", response_model=list[EmployeeOut])
def list_employees(db: Db):
    return db.exec(select(Employee).order_by(Employee.name, Employee.id)).all()


@app.post("/employees", response_model=EmployeeOut, status_code=201)
def add_employee(data: EmployeeIn, db: Db):
    person = _fill_employee(Employee(name=data.name, max_weekly_hours=data.max_weekly_hours), data)
    db.add(person)
    db.commit()
    return person


@app.put("/employees/{employee_id}", response_model=EmployeeOut)
def edit_employee(employee_id: int, data: EmployeeIn, db: Db):
    person = _fill_employee(_find(db, Employee, employee_id), data)
    db.commit()
    return person


@app.delete("/employees/{employee_id}", status_code=204)
def delete_employee(employee_id: int, db: Db):
    """Their shifts stay on the calendar and become empty."""
    person = _find(db, Employee, employee_id)
    for shift in person.shifts:
        shift.pinned = False
    db.delete(person)
    db.commit()


@app.post("/shifts", response_model=ShiftOut, status_code=201)
def add_shift(data: ShiftIn, db: Db):
    if data.employee_id is not None:
        _find(db, Employee, data.employee_id)
    shift = Shift(
        day=data.day,
        start_time=data.start_time,
        end_time=data.end_time,
        role=data.role.value,
        employee_id=data.employee_id,
        pinned=data.employee_id is not None,
    )
    db.add(shift)
    db.commit()
    return shift


@app.put("/shifts/{shift_id}/employee", response_model=ShiftOut)
def assign_shift(shift_id: int, data: AssignIn, db: Db):
    """Assign by hand. This is allowed even if it breaks a rule; the week then lists the problem."""
    shift = _find(db, Shift, shift_id)
    if data.employee_id is not None:
        _find(db, Employee, data.employee_id)
    shift.employee_id = data.employee_id
    shift.pinned = data.employee_id is not None
    db.commit()
    return shift


@app.delete("/shifts/{shift_id}", status_code=204)
def delete_shift(shift_id: int, db: Db):
    db.delete(_find(db, Shift, shift_id))
    db.commit()


@app.get("/weeks/{day}", response_model=WeekOut)
def get_week(day: date, db: Db):
    """The Monday-to-Sunday week that contains `day`."""
    return read_week(db, day)


@app.post("/weeks/{day}/generate", response_model=WeekOut)
def generate(day: date, db: Db):
    return fill_week(db, day)
