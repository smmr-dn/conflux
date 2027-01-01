from datetime import date, time, timedelta

from app.scheduler import DaysOff, Slot, Window, Worker, find_problems, generate_week, hours_for

MON = date(2027, 1, 4)


def worker(id, *roles, hours=40, days=range(7), start=6, end=20, off=()):
    windows = [Window(day, time(start), time(end)) for day in days]
    return Worker(id, f"W{id}", set(roles), hours, windows, list(off))


def slot(id, start, end, role="barista", day=0, worker_id=None, pinned=False):
    return Slot(id, MON + timedelta(days=day), time(start), time(end), role, worker_id, pinned)


def kinds(problems):
    return sorted(problem.kind for problem in problems)


def test_fills_a_shift_with_someone_trained_for_it():
    slots = [slot(1, 8, 12)]
    result = generate_week([worker(1, "cashier"), worker(2, "barista")], slots)
    assert slots[0].worker_id == 2
    assert result.problems == []
    assert result.log == ["W2 got Mon 08:00-12:00 barista"]


def test_shares_hours_fairly():
    people = [worker(1, "barista"), worker(2, "barista")]
    slots = [slot(i, 8, 12, day=i) for i in range(4)]
    generate_week(people, slots)
    assert [hours_for(person, slots) for person in people] == [8, 8]


def test_back_to_back_shifts_are_allowed_but_overlaps_are_not():
    slots = [slot(1, 8, 12), slot(2, 12, 16), slot(3, 15, 18)]
    result = generate_week([worker(1, "barista")], slots)
    assert [s.worker_id for s in slots] == [1, 1, None]
    assert "W1 is already working then" in result.problems[0].message


def test_respects_time_off_availability_and_hours():
    cases = {
        "has the day off": worker(1, "barista", off=[DaysOff(MON, MON)]),
        "isn't available then": worker(1, "barista", start=9),
        "would go over 3 hours": worker(1, "barista", hours=3),
    }
    for reason, person in cases.items():
        slots = [slot(1, 8, 12)]
        result = generate_week([person], slots)
        assert slots[0].worker_id is None
        assert kinds(result.problems) == ["unfilled"]
        assert reason in result.problems[0].message


def test_time_off_includes_its_last_day():
    person = worker(1, "barista", off=[DaysOff(MON, MON + timedelta(days=1))])
    slots = [slot(i, 8, 12, day=i) for i in range(3)]
    generate_week([person], slots)
    assert [s.worker_id for s in slots] == [None, None, 1]


def test_moves_someone_to_fill_a_shift_the_first_plan_missed():
    # Each shift has two possible people. The plan gives Monday to W1, whose 4 hours
    # are then gone. Friday's other candidate, W3, is already full from a pinned shift.
    # So W1 has to move to Friday, and W2 has to take Monday.
    people = [
        worker(1, "barista", hours=4, days=[0, 4]),
        worker(2, "barista", hours=4, days=[0]),
        worker(3, "barista", hours=4, days=[1, 4]),
    ]
    slots = [slot(1, 8, 12), slot(2, 8, 12, day=4), slot(3, 8, 12, day=1, worker_id=3, pinned=True)]
    result = generate_week(people, slots)
    assert [s.worker_id for s in slots] == [2, 1, 3]
    assert result.problems == []
    assert result.log[-1] == "Moved W1 to Fri 08:00-12:00 barista, and W2 took Mon 08:00-12:00 barista"


def test_never_changes_pinned_shifts_but_reports_them():
    slots = [slot(1, 8, 12, worker_id=1, pinned=True), slot(2, 10, 14, worker_id=1, pinned=True)]
    result = generate_week([worker(1, "cashier", hours=6), worker(2, "barista")], slots)
    assert [s.worker_id for s in slots] == [1, 1]
    assert kinds(result.problems) == ["double_booked", "over_hours", "wrong_role", "wrong_role"]


def test_rerunning_gives_the_same_week():
    people = [worker(1, "barista", hours=12), worker(2, "barista", hours=12)]
    slots = [slot(i, 8, 12, day=i) for i in range(6)]
    generate_week(people, slots)
    first = [s.worker_id for s in slots]
    generate_week(people, slots)
    assert [s.worker_id for s in slots] == first


def test_empty_week_has_no_problems():
    assert find_problems([worker(1, "barista")], []) == []
