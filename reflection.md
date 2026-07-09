# PawPal+ Project Reflection

## 1. System Design

**a. Initial design**

My initial UML design consists of the core entities which are Owner, Pet, Task, and Schedule. For Owner, each owner can be assigned to multiple Pets but each Pet can only be referenced to one Owner. The Pet class holds different properties that represent the Pet such as name, breed, type (dog or cat), weight, and color. The owner can add or edit pets. Also, they can retrieve the information of their own pets. Each Pet has mulitple Tasks, each of which is specified task type (such as walks, feeding, meds, enrichment, grooming, etc.), level of priority, contraints, and duration. Each task is editable and reassigned to different pets if needed. The Schedule class holds the Pet as one of its primary property since each pet has its own schedule. Multiple tasks are stored within one schedule.

**b. Design changes**

Claude gave me some helpful suggestions by adding two more entities (DailyScheduler and SchedulEntry) for my existing methods and their return type such as passing task into Owner.add_task(pet_id, task) or updated_pet into Owner.edit_pet(pet_id, updated_pet). It also extended Task to support real scheduling constraints: earliest_start, latest_end, is_recurring, and recurrence_rule. For relationship, Claude suggested adding more explicit relationships that are Scheduler uses Task, creates DailySchedule, DailySchedule contains ScheduleEntry, and ScheduleEntry references Task.

---

## 2. Scheduling Logic and Tradeoffs

**a. Constraints and priorities**

My scheduler considers priority and preferred start time as the factors that matter most when generating schedules. The preferred start time is also the deciding factor that helps my Scheduler detect task conflicts.

**b. Tradeoffs**

One tradeoff: `Scheduler._schedule_pet` gives every pet its own clock that starts fresh at `day_start`, rather than scheduling all pets against one shared timeline. This means two pets' tasks can legitimately land at the same wall-clock time. Rather than building a solver that prevents this upfront (which would need to know things like "can the owner actually do two things at once"), I let it happen and instead added `detect_conflicts()` to flag overlaps — same pet or across pets — as warnings after the fact.

This is reasonable for the scenario because the scheduler doesn't actually know the owner's real-world capacity (multiple people in the household, a dog walker, etc.), so hard-blocking overlaps would be presumptuous. Surfacing them as a warning instead keeps the scheduler simple and lets the owner make the final call.

---

## 3. AI Collaboration

**a. How you used AI**

I first sketched my own UML version with basic entities and methods from which Claude helped me extend with `DailySchedule`/`ScheduleEntry`, to implement features incrementally (recurring tasks, preferred-time scheduling, conflict detection). I also utilized Claude for UI tasks such as constructing dataframes using `st.dataframe` instead of tables with fixed width values, and to write the pytest suite in `test_pawpal_system.py`.

The prompt template that I find helpful is usually "Without patching my code, can you walk me through such and such problem...", or "This is what I want to do ... (describe what I have in mind) ... Can you guide me there?"

**b. Judgment and verification**

For sorting, I first asked Claude to implement the method for me with different sort keys: priority, completion status, and time. When the "Sort tasks" feature seemed broken, I didn't just take its first fix on faith — I actually flagged that sorting looked wrong, which led to finding that the per-pet sort was being concatenated instead of applied globally across pets.

---

## 4. Testing and Verification

**a. What you tested**

`test_pawpal_system.py` has 31 tests covering:

- **CRUD**: adding/editing/deleting pets and tasks on `Owner`, including the error paths (missing pet/task ID), and `assign_pet` moving a task between pets.
- **Recurrence**: `mark_complete()` for non-recurring, daily, and weekly tasks (correct next date, `Pending` status, and that the spawned task keeps the same pet and preferred time), plus an unrecognized frequency correctly spawning nothing.
- **Sorting**: all three `sort_tasks` keys (priority, preferred_time, status) and the fallback for an unrecognized key.
- **Scheduling**: sequential placement, the `day_end < day_start` error, completed tasks being excluded entirely (not just skipped-and-shown-as-unscheduled), tasks that don't fit landing in `unscheduled_tasks`, preferred-time pinning, graceful handling of an invalid time string, and multiple pets each getting their own day window.
- **Conflict detection**: same-pet overlaps, cross-pet overlaps, the no-overlap case, and an empty schedule list.

These mattered because several of them are regression tests for real bugs found during development — e.g. the cross-pet sort not actually producing a global order, and completed tasks incorrectly showing up in the "Could not fit" message instead of being dropped outright. Without a test pinning down the correct behavior, either bug could have silently come back.

**b. Confidence**

I am 80% confident with the scheduler with the help of Claude. If I had more time, I would test more on the edge cases: a day window that spans midnight, two tasks with duplicate `task_id`s, a weekly recurrence spawned right at a month/year boundary, and behavior with a very large number of tasks (the conflict detector is O(n²) over schedule entries).

---

## 5. Reflection

**a. What went well**

I would say I am satisfied with how the UI turned out, even though it is yet basic-looking and I am aware that there a lot more rooms for improvement. However, I am speaking from the perspective of a Streamlit-complete-beginner and Python-semi-beginner. Also, I am satified of how the UML came about well, proving the fact that as long as the system is thoroughly built in the first place, everything else coming after follows.

**b. What you would improve**

One real design wart worth that I would have considered: `tasks_by_pet` in `st.session_state` and each `Pet.tasks` list are two separate structures holding the same `Task` objects, kept in sync by hand at every call site (add/edit/delete/mark-complete). That's caused real bugs already (e.g. `edit_pet` silently dropping a pet's tasks unless the caller manually re-`assign_pet`s them first).

**c. Key takeaway**

To be honest, sometimes it feels like a competition between me and Claude. I have been trying my best not to have Claude build everything and trying to reimagine the overall logic everytime I could. However, it felt as if I had to compete with Claude to not have it be the one that understood the project better. It has been a real mind battle.
