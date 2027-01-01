"""Connects the database to the scheduler: load a week, run the rules, save the result."""

from datetime import date, timedelta

from sqlmodel import Session, select

from .models import Employee, Shift
from .scheduler import DaysOff, Slot, Window, Worker, find_problems, generate_week


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _load(session: Session, week_start: date) -> tuple[list[Shift], list[Worker], list[Slot]]:
    shifts = session.exec(
        select(Shift)
        .where(Shift.day >= week_start, Shift.day < week_start + timedelta(days=7))
        .order_by(Shift.day, Shift.start_time, Shift.id)
    ).all()
    workers = [
        Worker(
            id=person.id,
            name=person.name,
            roles=set(person.roles),
            max_weekly_hours=person.max_weekly_hours,
            availability=[Window(a.weekday, a.start_time, a.end_time) for a in person.availability],
            time_off=[DaysOff(t.start_date, t.end_date) for t in person.time_off],
        )
        for person in session.exec(select(Employee).order_by(Employee.id))
    ]
    slots = [Slot(s.id, s.day, s.start_time, s.end_time, s.role, s.employee_id, s.pinned) for s in shifts]
    return list(shifts), workers, slots


def read_week(session: Session, day: date) -> dict:
    week_start = monday_of(day)
    shifts, workers, slots = _load(session, week_start)
    return {"week_start": week_start, "shifts": shifts, "problems": find_problems(workers, slots)}


def fill_week(session: Session, day: date) -> dict:
    week_start = monday_of(day)
    shifts, workers, slots = _load(session, week_start)
    result = generate_week(workers, slots)
    for shift, slot in zip(shifts, slots, strict=True):
        shift.employee_id = slot.worker_id
    session.commit()
    return {"week_start": week_start, "shifts": shifts, "problems": result.problems, "log": result.log}
