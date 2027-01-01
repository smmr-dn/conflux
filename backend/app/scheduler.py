"""The scheduling rules. Plain Python: no database and no web code in this file.

`generate_week` runs the same loop as the original Conflux agent:

1. Plan   - give each open shift to someone who can work it, sharing hours fairly.
2. Check  - list everything wrong with the week.
3. Fix    - for each shift still empty, try moving one person to make room.
4. Report - return the week, a plain-language log, and any problems left over.

Shifts the manager assigned by hand are "pinned". The scheduler works around
them and never changes them, but it does report them if they break a rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time


@dataclass(frozen=True)
class Window:
    """A weekly slot when someone can work. weekday: 0 is Monday, 6 is Sunday."""

    weekday: int
    start: time
    end: time


@dataclass(frozen=True)
class DaysOff:
    start: date
    end: date  # the last day off, included


@dataclass
class Worker:
    id: int
    name: str
    roles: set[str]
    max_weekly_hours: float
    availability: list[Window] = field(default_factory=list)
    time_off: list[DaysOff] = field(default_factory=list)


@dataclass
class Slot:
    """One shift for one person."""

    id: int
    day: date
    start: time
    end: time
    role: str
    worker_id: int | None = None
    pinned: bool = False

    @property
    def hours(self) -> float:
        return (datetime.combine(self.day, self.end) - datetime.combine(self.day, self.start)).total_seconds() / 3600

    def overlaps(self, other: Slot) -> bool:
        return self.day == other.day and self.start < other.end and other.start < self.end

    def __str__(self) -> str:
        return f"{self.day:%a} {self.start:%H:%M}-{self.end:%H:%M} {self.role.replace('_', ' ')}"


@dataclass
class Problem:
    kind: str  # unfilled, wrong_role, time_off, unavailable, double_booked or over_hours
    message: str
    shift_ids: list[int]
    employee_id: int | None = None


@dataclass
class WeekResult:
    log: list[str]
    problems: list[Problem]


def hours_for(worker: Worker, slots: list[Slot]) -> float:
    return sum(slot.hours for slot in slots if slot.worker_id == worker.id)


def _personal_block(worker: Worker, slot: Slot) -> tuple[str, str] | None:
    """Why this person can't work this shift, ignoring their other shifts."""
    if slot.role not in worker.roles:
        return "wrong_role", f"isn't trained as {slot.role.replace('_', ' ')}"
    if any(off.start <= slot.day <= off.end for off in worker.time_off):
        return "time_off", "has the day off"
    fits = any(
        window.weekday == slot.day.weekday() and window.start <= slot.start and slot.end <= window.end
        for window in worker.availability
    )
    return None if fits else ("unavailable", "isn't available then")


def why_not(worker: Worker, slot: Slot, slots: list[Slot]) -> str | None:
    """Why this person can't take this shift, or None if they can."""
    block = _personal_block(worker, slot)
    if block:
        return block[1]
    others = [other for other in slots if other.worker_id == worker.id and other is not slot]
    if any(slot.overlaps(other) for other in others):
        return "is already working then"
    if hours_for(worker, others) + slot.hours > worker.max_weekly_hours:
        return f"would go over {worker.max_weekly_hours:g} hours"
    return None


def find_problems(workers: list[Worker], slots: list[Slot]) -> list[Problem]:
    """Check the whole week, including shifts assigned by hand."""
    by_id = {worker.id: worker for worker in workers}
    problems: list[Problem] = []

    for slot in slots:
        worker = by_id.get(slot.worker_id)
        if worker is None:
            reasons = [
                f"{candidate.name} {why_not(candidate, slot, slots) or 'is free'}"
                for candidate in workers
                if slot.role in candidate.roles
            ]
            detail = "; ".join(reasons) or "nobody is trained for this role"
            problems.append(Problem("unfilled", f"{slot} is empty: {detail}", [slot.id]))
            continue
        block = _personal_block(worker, slot)
        if block:
            problems.append(Problem(block[0], f"{worker.name} {block[1]}: {slot}", [slot.id], worker.id))

    for worker in workers:
        mine = [slot for slot in slots if slot.worker_id == worker.id]
        for index, first in enumerate(mine):
            for second in mine[index + 1 :]:
                if first.overlaps(second):
                    message = f"{worker.name} is double-booked: {first} and {second}"
                    problems.append(Problem("double_booked", message, [first.id, second.id], worker.id))
        total = hours_for(worker, slots)
        if total > worker.max_weekly_hours:
            message = f"{worker.name} has {total:g} hours, over their limit of {worker.max_weekly_hours:g}"
            problems.append(Problem("over_hours", message, [slot.id for slot in mine], worker.id))

    return problems


def _best_worker(slot: Slot, workers: list[Worker], slots: list[Slot]) -> Worker | None:
    """Of the people who can take this shift, pick whoever has used the least of their hours."""
    able = [worker for worker in workers if why_not(worker, slot, slots) is None]
    return min(able, key=lambda w: (hours_for(w, slots) / w.max_weekly_hours, w.id), default=None)


def _make_room(empty: Slot, workers: list[Worker], slots: list[Slot]) -> str | None:
    """Fill an empty shift by handing one of someone's other shifts to a colleague."""
    for worker in workers:
        if _personal_block(worker, empty):
            continue
        for given_up in slots:
            if given_up.worker_id != worker.id or given_up.pinned:
                continue
            given_up.worker_id = None
            if why_not(worker, empty, slots) is None:
                empty.worker_id = worker.id
                cover = _best_worker(given_up, [w for w in workers if w is not worker], slots)
                if cover:
                    given_up.worker_id = cover.id
                    return f"Moved {worker.name} to {empty}, and {cover.name} took {given_up}"
                empty.worker_id = None
            given_up.worker_id = worker.id
    return None


def generate_week(workers: list[Worker], slots: list[Slot]) -> WeekResult:
    """Fill in `worker_id` on every slot it can. Changes `slots` in place."""
    log: list[str] = []
    for slot in slots:
        if not slot.pinned:
            slot.worker_id = None

    # Plan. Hardest shifts first, so a flexible person isn't used up on an easy one.
    def options(slot: Slot) -> int:
        return sum(_personal_block(worker, slot) is None for worker in workers)

    open_slots = [slot for slot in slots if slot.worker_id is None]
    for slot in sorted(open_slots, key=lambda s: (options(s), s.day, s.start, s.id)):
        worker = _best_worker(slot, workers, slots)
        if worker:
            slot.worker_id = worker.id
            log.append(f"{worker.name} got {slot}")

    # Check and fix. Each success fills one shift and empties none, so this always ends.
    progress = True
    while progress:
        progress = False
        for slot in slots:
            if slot.worker_id is None and (change := _make_room(slot, workers, slots)):
                log.append(change)
                progress = True

    return WeekResult(log, find_problems(workers, slots))
