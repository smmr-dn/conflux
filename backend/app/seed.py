"""Fill an empty database with a sample café: python -m app.seed"""

from datetime import date, time, timedelta

from sqlmodel import Session, select

from .db import create_tables, engine
from .models import Availability, Employee, Shift, TimeOff
from .week import monday_of

EVERY_DAY = range(7)
WEEKDAYS = range(5)
WEEKEND = (5, 6)

# name, roles, most hours a week, days they can work, from, until
STAFF = [
    ("Maya", ["shift_lead", "barista"], 40, EVERY_DAY, 6, 19),
    ("Leo", ["shift_lead", "cashier"], 32, EVERY_DAY, 6, 19),
    ("Priya", ["barista"], 32, WEEKDAYS, 6, 19),
    ("Sam", ["barista", "cashier"], 24, EVERY_DAY, 11, 19),
    ("Noor", ["cashier"], 30, EVERY_DAY, 7, 19),
    ("Diego", ["kitchen"], 36, EVERY_DAY, 6, 15),
    ("Jo", ["barista", "cashier"], 36, EVERY_DAY, 7, 19),
    ("Ava", ["kitchen", "barista"], 20, (3, 4, *WEEKEND), 6, 19),
]

# role, start hour, end hour: one of each, every day
DAILY_SHIFTS = [
    ("shift_lead", 6, 12),
    ("barista", 7, 13),
    ("barista", 12, 18),
    ("cashier", 8, 13),
    ("cashier", 13, 18),
    ("kitchen", 7, 13),
]


def seed(session: Session, week_start: date) -> None:
    for name, roles, hours, days, start, end in STAFF:
        session.add(
            Employee(
                name=name,
                roles=roles,
                max_weekly_hours=hours,
                availability=[Availability(weekday=d, start_time=time(start), end_time=time(end)) for d in days],
                time_off=[TimeOff(start_date=week_start + timedelta(days=2), end_date=week_start + timedelta(days=2))]
                if name == "Diego"
                else [],
            )
        )
    for offset in EVERY_DAY:
        for role, start, end in DAILY_SHIFTS:
            session.add(
                Shift(day=week_start + timedelta(days=offset), start_time=time(start), end_time=time(end), role=role)
            )
    session.commit()


if __name__ == "__main__":
    create_tables()
    with Session(engine) as db:
        if db.exec(select(Employee)).first() or db.exec(select(Shift)).first():
            print("The database already has data, so nothing was added.")
        else:
            monday = monday_of(date.today())
            seed(db, monday)
            print(f"Added {len(STAFF)} staff and a week of empty shifts starting {monday}.")
