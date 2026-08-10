# Model Card: PawPal+

PawPal+ isn't a trained ML model — it's a rule-based scheduler (`Scheduler` / `ScheduleAgent` in `pawpal_system.py`) built with heavy AI assistance. This card answers the same questions a model card would, adapted for that system.

## 1. Limitations or biases in the system

- **`constraints` is collected but never enforced.** `Task.constraints` is a free-text list the owner fills in through the UI (`app.py`) and it's stored and displayed, but `Scheduler.filter_by_constraints()` only checks `task.duration <= available_minutes` — it never reads `task.constraints` at all. The field is decorative right now, not a real scheduling input. This is a limitation worth calling out plainly rather than letting the UI imply it does something it doesn't.
- **Single-caretaker assumption.** `create_daily_plan` runs one clock across all of an owner's pets in sequence, which models one person doing all the caretaking. Multi-person households or a dog walker aren't represented, so the schedule can look tighter than someone's real capacity — or looser, if they have help.
- **Pet order is a structural advantage.** Because pets are scheduled in `owner.pets` order against a shared clock, whichever pet was added first gets first claim on the day's early time slots. Two owners with identical tasks but pets added in a different order get different schedules.
- **Conflict resolution isn't complete.** `ScheduleAgent.build_resolved_plan()` fixes at most one conflict pair per attempt, bounded by `max_attempts` (default 3). If there are more independent conflicts than that, some are left unresolved — silently favoring whichever conflict `find_conflict_pairs()` happens to return first (again, an artifact of pet/entry order, not of which conflict matters most).
- **Silent fallback on bad priority values.** `_priority_sort_key` treats any `priority` string that isn't `"high"`/`"medium"`/`"low"` (case-insensitive) as lowest-priority, with no warning. A typo in priority silently demotes a task instead of raising.
- **No timezone or midnight-spanning support**, and the conflict detector is O(n²) over schedule entries, so it doesn't scale to very large task lists.

## 2. Could this be misused, and how would you prevent that?

*(This one's genuinely yours to answer with intent in mind — here's my honest read of the actual attack surface, which you should sanity-check or replace.)*

There's no sensitive capability here (no network calls, no code execution, no access to real pet-care providers) — the realistic misuse cases are more about data handling than the scheduling logic itself:

- **Cross-session data leakage**, if this were ever deployed for more than one person at once. Streamlit's `st.session_state` is per-browser-session by default, so as long as it stays a single-user local app (as it is now), this isn't live — but it would need real per-user session isolation (or auth) before any multi-tenant deployment.
- **Resource exhaustion via a huge task list**, exploiting the O(n²) conflict detector — someone entering thousands of tasks could make a single request slow. Mitigation would be a sane upper bound on tasks-per-owner enforced at input time.
- **Garbage-in scheduling**, e.g. deliberately malformed `priority`/`preferred_time` strings to game the conflict-resolution winner logic (`_resolution_key`). Low stakes here since the only "victim" is the same owner entering the data, but the fix is the same one from §1: validate `priority` and time strings at the input boundary instead of silently falling back.

## 3. What surprised you while testing reliability?

*(Draft below from what the test suite and git history actually show — swap in your own if a different moment stands out more.)*

The biggest one: changing `create_daily_plan` from "each pet gets its own `day_start`-`day_end` window" to "pets share one running clock" silently broke an existing, passing test (`schedules[1].entries[0].start_time` moved from `"08:00"` to `"08:20"`) — not because the new logic was wrong, but because the old test had baked in the old (unrealistic) assumption as if it were a guarantee. It was a good reminder that a green test suite only proves the code matches what you last decided was correct, not that the decision itself was right.

The other one was the `max_attempts=0` case for `ScheduleAgent.build_resolved_plan()`. I expected "resolve conflicts" to either resolve them or fail loudly; instead it quietly returns the *original* unresolved plan with an empty log when the attempt budget is zero. That's correct by design — it's a real guardrail against an unbounded resolution loop, not a bug — but it means the return value alone can't tell you whether the plan is conflict-free without separately calling `detect_conflicts()` on it, which is easy to forget as a caller.

## 4. AI collaboration on this project

I used Claude iteratively rather than handing over the whole design — sketching my own UML first, then asking Claude to extend specific pieces (recurring tasks, preferred-time scheduling, conflict detection, later the `ScheduleAgent` resolution loop), and writing the pytest suite in `test_pawpal_system.py` alongside it.

**A helpful suggestion:** extending the original three-entity design (`Owner`, `Pet`, `Task`) with `DailySchedule` and `ScheduleEntry` as separate classes, rather than bolting scheduling fields directly onto `Task`. That separation is what later made `ScheduleAgent.build_resolved_plan()` possible without touching `Task` at all — it only needed to move `ScheduleEntry` objects around and mutate `DailySchedule.entries`.

**A flawed one:** the first `sort_tasks` implementation looked right at a glance but was sorting each pet's tasks independently and concatenating the results, rather than sorting across all of the owner's tasks globally. It read as sorted because each per-pet chunk was internally in order — the bug only showed up when I actually looked at task order *across* pets. I didn't take the fix on faith either; catching that it looked wrong in the first place, before asking for a fix, was the actual save.
