# PawPal+ Project Reflection

## 1. System Design

**a. Initial design**

My initial UML design consists of the core entities which are Owner, Pet, Task, and Schedule. For Owner, each owner can be assigned to multiple Pets but each Pet can only be referenced to one Owner. The Pet class holds different properties that represent the Pet such as name, breed, type (dog or cat), weight, and color. The owner can add or edit pets. Also, they can retrieve the information of their own pets. Each Pet has mulitple Tasks, each of which is specified task type (such as walks, feeding, meds, enrichment, grooming, etc.), level of priority, contraints, and duration. Each task is editable and reassigned to different pets if needed. The Schedule class holds the Pet as one of its primary property since each pet has its own schedule. Multiple tasks are stored within one schedule.

**b. Design changes**

Claude gave me some helpful suggestions by adding two more entities (DailyScheduler and SchedulEntry) for my existing methods and their return type such as passing task into Owner.add_task(pet_id, task) or updated_pet into Owner.edit_pet(pet_id, updated_pet). It also extended Task to support real scheduling constraints: earliest_start, latest_end, is_recurring, and recurrence_rule. For relationship, Claude suggested adding more explicit relationships that are Scheduler uses Task, creates DailySchedule, DailySchedule contains ScheduleEntry, and ScheduleEntry references Task.

Later on I added a fourth entity, `ScheduleAgent`, once detecting conflicts stopped being enough — it wraps a `Scheduler` and actively resolves the conflicts `detect_conflicts()` flags instead of just reporting them (see 2b).

---

## 2. Scheduling Logic and Tradeoffs

**a. Constraints and priorities**

My scheduler considers priority and preferred start time as the factors that matter most when generating schedules. The preferred start time is also the deciding factor that helps my Scheduler detect task conflicts.

**b. Tradeoffs**

One tradeoff: `Scheduler.create_daily_plan` walks a single clock across the owner's pets in order — one caretaker, one day — so the second pet's tasks pick up where the first pet's left off instead of each pet getting its own fresh `day_start`-to-`day_end` window. I originally had each pet scheduled against its own window, which was simpler but unrealistic: it implicitly assumed the owner (or however many hands are actually doing the caretaking) could do two pets' tasks in parallel. Sharing one clock is more honest about that constraint, but it also means pet order now matters — whichever pet is scheduled first gets first claim on the day's early minutes.

Even with a shared clock, preferred-time tasks are still pinned to their requested slot rather than the running clock, so two pets can still legitimately want the same slot. Rather than building a solver that prevents this upfront, I let it happen and added `detect_conflicts()` to flag overlaps — same pet or across pets — as warnings after the fact.

This is reasonable for the scenario because the scheduler doesn't actually know the owner's real-world capacity (multiple people in the household, a dog walker, etc.), so hard-blocking overlaps would be presumptuous. Surfacing them as a warning instead keeps the scheduler simple and lets the owner make the final call.

**c. From detection to resolution**

Flagging conflicts turned out to be only half the job — the owner still had to manually re-time or drop a task every time one came up. I added `ScheduleAgent.build_resolved_plan()` to close that loop: it runs `create_daily_plan`, then repeatedly takes the first structured conflict pair from `find_conflict_pairs()` and resolves it — the lower-priority (or, at equal priority, the later/floating) task gets bumped to start right after the winner ends, or dropped to `unscheduled_tasks` if bumping it would run past `day_end`.

The loop is bounded by a `max_attempts` guardrail (default 3): each iteration fixes at most one conflict pair, so it's a plain bounded loop rather than "resolve until clean," and it terminates on attempt count alone — no pathological input can make it spin forever. The tradeoff is that it isn't complete: if there are more independent conflict pairs than `max_attempts`, it gives up with some genuinely unresolved (the caller — `app.py` — still runs `detect_conflicts()` afterward and shows whatever's left as warnings). I picked "resolve up to N, then surface the remainder" over either raising an unbounded number of resolution attempts or trying to solve all conflicts optimally in one pass, since the owner is still the backstop either way.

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

`test_pawpal_system.py` has 41 tests covering:

- **CRUD**: adding/editing/deleting pets and tasks on `Owner`, including the error paths (missing pet/task ID), and `assign_pet` moving a task between pets.
- **Recurrence**: `mark_complete()` for non-recurring, daily, and weekly tasks (correct next date, `Pending` status, and that the spawned task keeps the same pet and preferred time), plus an unrecognized frequency correctly spawning nothing.
- **Sorting**: all three `sort_tasks` keys (priority, preferred_time, status) and the fallback for an unrecognized key.
- **Scheduling**: sequential placement, the `day_end < day_start` error, completed tasks being excluded entirely (not just skipped-and-shown-as-unscheduled), tasks that don't fit landing in `unscheduled_tasks`, preferred-time pinning, graceful handling of an invalid time string, and multiple pets sharing one running clock across the day rather than each getting a fresh window.
- **Conflict detection**: same-pet overlaps, cross-pet overlaps, the no-overlap case, and an empty schedule list — plus `find_conflict_pairs`, the structured (non-string) version `ScheduleAgent` consumes, covering the same overlap/no-overlap/empty-list cases.
- **`DailySchedule.remove_entry`**: totals and `remaining_minutes` update correctly, and a task already in `unscheduled_tasks` isn't duplicated — this mirrors `add_entry`, so it gets the same scrutiny.
- **Conflict resolution (`ScheduleAgent.build_resolved_plan`)**: a no-conflict plan passes through untouched; a lower-priority task gets bumped after a higher-priority one; at equal priority, a pinned (preferred-time) task wins over a floating one; a bumped task that would run past `day_end` gets dropped to `unscheduled_tasks` instead, with a log entry saying so; and — the `max_attempts` guardrail — passing `max_attempts=0` gives up immediately with an empty log and the conflict still reported by `detect_conflicts()`, rather than resolving anyway or raising.

These mattered because several of them are regression tests for real bugs found during development — e.g. the cross-pet sort not actually producing a global order, and completed tasks incorrectly showing up in the "Could not fit" message instead of being dropped outright. Without a test pinning down the correct behavior, either bug could have silently come back.

**b. Confidence**

I am 80% confident with the scheduler with the help of Claude. If I had more time, I would test more on the edge cases: a day window that spans midnight, two tasks with duplicate `task_id`s, a weekly recurrence spawned right at a month/year boundary, behavior with a very large number of tasks (the conflict detector is O(n²) over schedule entries), and a scenario with more independent conflict pairs than `build_resolved_plan`'s default `max_attempts=3` — right now each attempt only resolves the first pair `find_conflict_pairs()` returns, so I haven't actually proven what the plan looks like when the owner has, say, five simultaneous conflicts instead of one or two.

---

## 5. Reflection

**a. What went well**

I would say I am satisfied with how the UI turned out, even though it is yet basic-looking and I am aware that there a lot more rooms for improvement. However, I am speaking from the perspective of a Streamlit-complete-beginner and Python-semi-beginner. Also, I am satified of how the UML came about well, proving the fact that as long as the system is thoroughly built in the first place, everything else coming after follows.

**b. What you would improve**

One real design wart worth that I would have considered: `tasks_by_pet` in `st.session_state` and each `Pet.tasks` list are two separate structures holding the same `Task` objects, kept in sync by hand at every call site (add/edit/delete/mark-complete). That's caused real bugs already (e.g. `edit_pet` silently dropping a pet's tasks unless the caller manually re-`assign_pet`s them first).

**c. Key takeaway**

To be honest, sometimes it feels like a competition between me and Claude. I have been trying my best not to have Claude build everything and trying to reimagine the overall logic everytime I could. However, it felt as if I had to compete with Claude to not have it be the one that understood the project better. It has been a real mind battle.
