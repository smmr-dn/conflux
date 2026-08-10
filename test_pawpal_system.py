import pytest

from pawpal_system import Owner, Pet, Task, Scheduler, ScheduleAgent, DailySchedule, ScheduleEntry


def make_owner(owner_id="o1") -> Owner:
    return Owner(owner_id=owner_id, first_name="A", last_name="B", phone_number="555", address="addr")


def make_pet(pet_id="p1", name="Rex") -> Pet:
    return Pet(pet_id=pet_id, name=name, breed="Lab", weight=40)


def make_task(task_id="t1", task_type="walk", duration=20, priority="medium",
              is_recurring=False, frequency="", completion_status="Pending", **overrides) -> Task:
    return Task(
        task_id=task_id,
        task_type=task_type,
        duration=duration,
        priority=priority,
        is_recurring=is_recurring,
        frequency=frequency,
        completion_status=completion_status,
        **overrides,
    )


# ---- Owner / Pet / Task CRUD -------------------------------------------------


def test_add_pet_and_get_pet():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)

    assert owner.get_pet("p1") is pet
    assert pet.owner is owner
    assert owner.get_pet("missing") is None


def test_add_task_assigns_to_pet():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    task = make_task()

    owner.add_task("p1", task)

    assert task in pet.tasks
    assert task.pet is pet


def test_add_task_raises_for_missing_pet():
    owner = make_owner()
    with pytest.raises(ValueError):
        owner.add_task("missing", make_task())


def test_edit_task_replaces_task_in_place():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="t1", task_type="walk"))

    updated = make_task(task_id="t1", task_type="run")
    owner.edit_task("p1", "t1", updated)

    assert pet.tasks == [updated]
    assert updated.pet is pet


def test_edit_task_raises_for_missing_task():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    with pytest.raises(ValueError):
        owner.edit_task("p1", "missing", make_task())


def test_delete_task_removes_it():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="t1"))
    owner.add_task("p1", make_task(task_id="t2"))

    owner.delete_task("p1", "t1")

    assert [t.task_id for t in pet.tasks] == ["t2"]


def test_edit_pet_preserves_tasks_when_caller_carries_them_over():
    """Owner.edit_pet swaps in a whole new Pet object; callers must move tasks
    over first (as app.py's edit_pet_dialog does) or they're orphaned."""
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    task = make_task()
    owner.add_task("p1", task)

    updated_pet = Pet(pet_id="p1", name="Rexy", breed="Golden Lab", weight=45)
    task.assign_pet(updated_pet)
    owner.edit_pet("p1", updated_pet)

    assert owner.get_pet("p1") is updated_pet
    assert updated_pet.tasks == [task]
    assert task.pet is updated_pet


def test_assign_pet_moves_task_between_pets():
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    task = make_task()
    task.assign_pet(pet_a)

    task.assign_pet(pet_b)

    assert task not in pet_a.tasks
    assert task in pet_b.tasks
    assert task.pet is pet_b


# ---- Task.mark_complete / recurrence -----------------------------------------


def test_mark_complete_non_recurring_returns_none():
    task = make_task(is_recurring=False)
    next_task = task.mark_complete()

    assert task.completion_status == "Completed"
    assert next_task is None


def test_mark_complete_daily_spawns_next_day():
    task = make_task(is_recurring=True, frequency="daily", due_date="2026-07-08")
    next_task = task.mark_complete()

    assert next_task is not None
    assert next_task.due_date == "2026-07-09"
    assert next_task.completion_status == "Pending"
    assert next_task.task_type == task.task_type


def test_mark_complete_weekly_spawns_next_week():
    task = make_task(is_recurring=True, frequency="weekly", due_date="2026-07-08")
    next_task = task.mark_complete()

    assert next_task is not None
    assert next_task.due_date == "2026-07-15"


def test_mark_complete_carries_pet_and_preferred_time():
    pet = make_pet()
    task = make_task(is_recurring=True, frequency="daily", preferred_time="09:00")
    task.assign_pet(pet)

    next_task = task.mark_complete()

    assert next_task is not None
    assert next_task.pet is pet
    assert next_task in pet.tasks
    assert next_task.preferred_time == "09:00"


def test_mark_complete_unknown_frequency_returns_none():
    task = make_task(is_recurring=True, frequency="monthly")
    assert task.mark_complete() is None


# ---- Scheduler.sort_tasks -----------------------------------------------------


def test_sort_tasks_by_priority_default():
    high = make_task(task_id="high", priority="high")
    medium = make_task(task_id="medium", priority="medium")
    low = make_task(task_id="low", priority="low")

    result = Scheduler().sort_tasks([low, medium, high])

    assert [t.task_id for t in result] == ["high", "medium", "low"]


def test_sort_tasks_by_preferred_time_pushes_unset_last():
    early = make_task(task_id="early", preferred_time="08:00")
    late = make_task(task_id="late", preferred_time="14:00")
    unset = make_task(task_id="unset")

    result = Scheduler().sort_tasks([unset, late, early], by="preferred_time")

    assert [t.task_id for t in result] == ["early", "late", "unset"]


def test_sort_tasks_by_status_pending_before_completed():
    completed = make_task(task_id="done", completion_status="Completed")
    pending = make_task(task_id="todo", completion_status="Pending")

    result = Scheduler().sort_tasks([completed, pending], by="status")

    assert [t.task_id for t in result] == ["todo", "done"]


def test_sort_tasks_unknown_key_falls_back_to_priority():
    high = make_task(task_id="high", priority="high")
    low = make_task(task_id="low", priority="low")

    result = Scheduler().sort_tasks([low, high], by="bogus")

    assert [t.task_id for t in result] == ["high", "low"]


# ---- Scheduler.filter_by_constraints ------------------------------------------


def test_filter_by_constraints_excludes_tasks_over_budget():
    fits = make_task(task_id="fits", duration=10)
    too_long = make_task(task_id="too_long", duration=30)

    result = Scheduler().filter_by_constraints([fits, too_long], available_minutes=20)

    assert result == [fits]


# ---- Scheduler.create_daily_plan / _schedule_pet ------------------------------


def test_create_daily_plan_schedules_tasks_sequentially():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="t1", duration=20, priority="high"))
    owner.add_task("p1", make_task(task_id="t2", duration=10, priority="low"))

    schedule = Scheduler(day_start="08:00", day_end="21:00").create_daily_plan(owner)[0]

    assert [e.task.task_id for e in schedule.entries if e.task is not None] == ["t1", "t2"]
    assert schedule.entries[0].start_time == "08:00"
    assert schedule.entries[0].end_time == "08:20"
    assert schedule.entries[1].start_time == "08:20"
    assert schedule.entries[1].end_time == "08:30"
    assert schedule.total_minutes_used == 30
    assert schedule.unscheduled_tasks == []


def test_create_daily_plan_raises_when_day_end_before_day_start():
    owner = make_owner()
    with pytest.raises(ValueError):
        Scheduler(day_start="21:00", day_end="08:00").create_daily_plan(owner)


def test_completed_tasks_are_skipped_entirely():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="done", completion_status="Completed"))
    owner.add_task("p1", make_task(task_id="todo", completion_status="Pending"))

    schedule = Scheduler(day_start="08:00", day_end="21:00").create_daily_plan(owner)[0]

    assert [e.task.task_id for e in schedule.entries] == ["todo"] # type: ignore
    assert schedule.unscheduled_tasks == []


def test_tasks_that_dont_fit_are_marked_unscheduled():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="big", duration=999))

    schedule = Scheduler(day_start="08:00", day_end="09:00").create_daily_plan(owner)[0]

    assert schedule.entries == []
    assert [t.task_id for t in schedule.unscheduled_tasks] == ["big"]


def test_preferred_time_task_is_pinned_to_requested_slot():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="pinned", duration=20, preferred_time="14:00"))
    owner.add_task("p1", make_task(task_id="auto", duration=20))

    schedule = Scheduler(day_start="08:00", day_end="21:00").create_daily_plan(owner)[0]
    by_id = {e.task.task_id: e for e in schedule.entries if e.task is not None}

    assert by_id["pinned"].start_time == "14:00"
    assert by_id["auto"].start_time == "08:00"


def test_preferred_time_invalid_format_falls_back_to_auto_schedule():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="bad_time", duration=20, preferred_time="not-a-time"))

    schedule = Scheduler(day_start="08:00", day_end="21:00").create_daily_plan(owner)[0]

    assert schedule.entries[0].task is not None
    assert schedule.entries[0].task.task_id == "bad_time"
    assert schedule.entries[0].start_time == "08:00"


def test_multiple_pets_share_day_budget_sequentially():
    owner = make_owner()
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    owner.add_pet(pet_a)
    owner.add_pet(pet_b)
    owner.add_task("p1", make_task(task_id="a1", duration=20))
    owner.add_task("p2", make_task(task_id="b1", duration=20))

    schedules = Scheduler(day_start="08:00", day_end="21:00").create_daily_plan(owner)

    assert schedules[0].entries[0].start_time == "08:00"
    # pets share one running clock across the day, so pet_b picks up where
    # pet_a's 20-minute task left off instead of restarting at day_start
    assert schedules[1].entries[0].start_time == "08:20"


# ---- Scheduler.detect_conflicts -----------------------------------------------


def test_detect_conflicts_flags_overlap_across_different_pets():
    owner = make_owner()
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    owner.add_pet(pet_a)
    owner.add_pet(pet_b)
    owner.add_task("p1", make_task(task_id="a1", duration=20, preferred_time="09:00"))
    owner.add_task("p2", make_task(task_id="b1", duration=20, preferred_time="09:00"))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    schedules = scheduler.create_daily_plan(owner)
    conflicts = scheduler.detect_conflicts(schedules)

    assert len(conflicts) == 1
    assert "different pets" in conflicts[0]


def test_detect_conflicts_flags_overlap_same_pet():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="a", duration=30, preferred_time="09:00"))
    owner.add_task("p1", make_task(task_id="b", duration=30, preferred_time="09:15"))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    schedules = scheduler.create_daily_plan(owner)
    conflicts = scheduler.detect_conflicts(schedules)

    assert len(conflicts) == 1
    assert "same pet" in conflicts[0]


def test_detect_conflicts_returns_empty_when_no_overlap():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="a", duration=20))
    owner.add_task("p1", make_task(task_id="b", duration=20))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    schedules = scheduler.create_daily_plan(owner)

    assert scheduler.detect_conflicts(schedules) == []


def test_detect_conflicts_handles_empty_schedule_list():
    assert Scheduler().detect_conflicts([]) == []


# ---- Scheduler.explain_plan ----------------------------------------------------


def test_explain_plan_no_tasks_message():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    schedule = scheduler.create_daily_plan(owner)[0]

    assert scheduler.explain_plan(schedule) == f"No tasks scheduled for Rex on {schedule.date}."


def test_explain_plan_lists_entries_and_unscheduled():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="fits", duration=20))
    owner.add_task("p1", make_task(task_id="too_big", duration=999))

    scheduler = Scheduler(day_start="08:00", day_end="09:00")
    schedule = scheduler.create_daily_plan(owner)[0]
    explanation = scheduler.explain_plan(schedule)

    assert "08:00-08:20: walk" in explanation
    assert "Could not fit: walk" in explanation


# ---- Scheduler.find_conflict_pairs ---------------------------------------------


def test_find_conflict_pairs_returns_structured_tuples():
    owner = make_owner()
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    owner.add_pet(pet_a)
    owner.add_pet(pet_b)
    owner.add_task("p1", make_task(task_id="a1", duration=20, preferred_time="09:00"))
    owner.add_task("p2", make_task(task_id="b1", duration=20, preferred_time="09:00"))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    schedules = scheduler.create_daily_plan(owner)
    pairs = scheduler.find_conflict_pairs(schedules)

    assert len(pairs) == 1
    schedule_a, entry_a, schedule_b, entry_b = pairs[0]
    assert {entry_a.task.task_id if entry_a.task is not None else None, entry_b.task.task_id if entry_b.task is not None else None} == {"a1", "b1"}
    assert schedule_a.pet is not schedule_b.pet


def test_find_conflict_pairs_empty_when_no_overlap():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="a", duration=20))
    owner.add_task("p1", make_task(task_id="b", duration=20))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    schedules = scheduler.create_daily_plan(owner)

    assert scheduler.find_conflict_pairs(schedules) == []


def test_find_conflict_pairs_handles_empty_schedule_list():
    assert Scheduler().find_conflict_pairs([]) == []


# ---- DailySchedule.remove_entry -------------------------------------------------


def test_remove_entry_updates_totals_and_unscheduled():
    task = make_task(task_id="a", duration=20)
    entry = ScheduleEntry(task=task, start_time="08:00", end_time="08:20", reason_selected="priority=medium")
    schedule = DailySchedule(
        schedule_id="p1-2024-01-01",
        date="2024-01-01",
        entries=[entry],
        total_minutes_used=20,
        remaining_minutes=100,
    )

    schedule.remove_entry(entry)

    assert schedule.entries == []
    assert schedule.total_minutes_used == 0
    assert schedule.remaining_minutes == 120
    assert task in schedule.unscheduled_tasks


def test_remove_entry_does_not_duplicate_already_unscheduled_task():
    task = make_task(task_id="a", duration=20)
    entry = ScheduleEntry(task=task, start_time="08:00", end_time="08:20", reason_selected="")
    schedule = DailySchedule(schedule_id="s1", date="2024-01-01", entries=[entry], unscheduled_tasks=[task])

    schedule.remove_entry(entry)

    assert schedule.unscheduled_tasks.count(task) == 1


# ---- ScheduleAgent.build_resolved_plan ------------------------------------------


def test_build_resolved_plan_noop_when_no_conflicts():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="a", duration=20))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    agent = ScheduleAgent(scheduler)

    schedules, log = agent.build_resolved_plan(owner)

    assert log == []
    assert schedules[0].entries[0].start_time == "08:00"


def test_build_resolved_plan_bumps_lower_priority_task():
    owner = make_owner()
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    owner.add_pet(pet_a)
    owner.add_pet(pet_b)
    owner.add_task("p1", make_task(task_id="high", duration=20, priority="high", preferred_time="09:00"))
    owner.add_task("p2", make_task(task_id="low", duration=20, priority="low", preferred_time="09:00"))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    agent = ScheduleAgent(scheduler)

    schedules, log = agent.build_resolved_plan(owner)

    entries = {e.task.task_id: e for s in schedules for e in s.entries if e.task is not None}
    assert entries["high"].start_time == "09:00"
    assert entries["low"].start_time == "09:20"
    assert entries["low"].end_time == "09:40"
    assert len(log) == 1
    assert scheduler.detect_conflicts(schedules) == []


def test_build_resolved_plan_prefers_pinned_task_over_floating_at_equal_priority():
    owner = make_owner()
    pet = make_pet()
    owner.add_pet(pet)
    owner.add_task("p1", make_task(task_id="pinned_task", duration=20, priority="medium", preferred_time="08:00"))
    owner.add_task("p1", make_task(task_id="floating_task", duration=20, priority="medium"))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    agent = ScheduleAgent(scheduler)

    schedules, log = agent.build_resolved_plan(owner)

    entries = {e.task.task_id: e for e in schedules[0].entries if e.task is not None}
    assert entries["pinned_task"].start_time == "08:00"
    assert entries["floating_task"].start_time == "08:20"
    assert scheduler.detect_conflicts(schedules) == []


def test_build_resolved_plan_moves_loser_to_unscheduled_when_no_room():
    owner = make_owner()
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    owner.add_pet(pet_a)
    owner.add_pet(pet_b)
    owner.add_task("p1", make_task(task_id="high", duration=5, priority="high", preferred_time="09:00"))
    owner.add_task("p2", make_task(task_id="low", duration=20, priority="low", preferred_time="09:03"))

    # high (09:00-09:05) and low (09:03-09:23) overlap. Both fit the day's duration
    # budget (5 + 20 = 25 minutes) so both get placed as real entries first — but
    # bumping low to start after high ends (09:05-09:25) runs past day_end (09:25).
    scheduler = Scheduler(day_start="08:00", day_end="08:25")
    agent = ScheduleAgent(scheduler)

    schedules, log = agent.build_resolved_plan(owner)

    low_schedule = next(s for s in schedules if s.pet is not None and s.pet.pet_id == "p2")
    assert low_schedule.entries == []
    assert [t.task_id for t in low_schedule.unscheduled_tasks] == ["low"]
    assert any("unscheduled" in line for line in log)
    assert scheduler.detect_conflicts(schedules) == []


def test_build_resolved_plan_gives_up_after_max_attempts():
    owner = make_owner()
    pet_a = make_pet("p1", "Rex")
    pet_b = make_pet("p2", "Milo")
    owner.add_pet(pet_a)
    owner.add_pet(pet_b)
    owner.add_task("p1", make_task(task_id="a", duration=20, preferred_time="09:00"))
    owner.add_task("p2", make_task(task_id="b", duration=20, preferred_time="09:00"))

    scheduler = Scheduler(day_start="08:00", day_end="21:00")
    agent = ScheduleAgent(scheduler)

    schedules, log = agent.build_resolved_plan(owner, max_attempts=0)

    assert log == []
    assert len(scheduler.detect_conflicts(schedules)) == 1
