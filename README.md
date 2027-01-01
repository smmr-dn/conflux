# Conflux (formerly PawPal+)

> Conflux is becoming a shift scheduling app for cafés. The new backend is in [`backend/`](backend/README.md). Everything below describes the original pet-care app, which still runs.

A Streamlit app that plans a pet owner's daily care tasks — and, unlike a plain scheduler, **checks its own output for conflicts and fixes them itself** before handing the plan back to the owner.

## Original project (Modules 1–3)

PawPal+ started as a Modules 1–3 project: a rule-based Python system (`Owner` / `Pet` / `Task` / `Scheduler`) that let an owner track care tasks for one or more pets, sort and filter them by priority, preferred time, or completion status, and generate a daily schedule within a configurable day window, exposed through a Streamlit UI (`app.py`). Its scheduler could *detect* scheduling conflicts (two tasks landing on overlapping time slots) and surface them as warnings, but resolving a conflict was left entirely to the owner.

This repo extends that original project with an **agentic layer** (`ScheduleAgent`) that closes the loop the original scheduler left open — see [Agentic Workflow](#agentic-workflow) below.

## Why it matters

A static "here's your schedule, good luck" tool still leaves the busiest part of the job — noticing that 9am walk and 9am vet call both landed on Rex and Milo's day, and deciding which one moves — to the owner. PawPal+ tries to actually finish that job: propose a plan, check it against itself, resolve what it can within a bounded number of tries, and only ever hand back to the owner the conflicts it genuinely couldn't resolve.

## Architecture Overview

Two diagrams live in [`assets/diagrams/`](assets/diagrams/):

- **[`uml.mmd`](assets/diagrams/uml.mmd)** — the class structure. `Owner` has many `Pet`s, each `Pet` has many `Task`s. `Scheduler` turns an `Owner`'s pets and tasks into one `DailySchedule` per pet, each holding `ScheduleEntry` objects (a task pinned to a start/end time). `ScheduleAgent` wraps a `Scheduler` and operates on those same `DailySchedule`/`ScheduleEntry` objects to resolve conflicts after the fact.
- **[`system_diagram.mmd`](assets/diagrams/system_diagram.mmd)** — the end-to-end flow: Streamlit input → agentic core → output → human review, plus how the test suite exercises the agentic core directly, bypassing the UI.

### Agentic Workflow

The core of this project is `ScheduleAgent.build_resolved_plan()` (`pawpal_system.py`), a small **plan → check → resolve → report** loop, not a one-shot function call:

1. **Plan** — `Scheduler.create_daily_plan(owner)` builds an initial daily schedule per pet, walking one shared clock across all of the owner's pets in order (one caretaker, one day).
2. **Check** — `Scheduler.find_conflict_pairs(schedules)` scans every pair of scheduled entries for overlapping time ranges — same pet or across pets — and returns them as structured `(schedule, entry, schedule, entry)` tuples the agent can act on (as opposed to `detect_conflicts()`, which returns human-readable strings for display, not for the agent to parse).
3. **Resolve** — for the first conflict pair found, `ScheduleAgent.resolve_conflicts()` picks a winner by priority (ties broken by preferred-time-pinned-over-floating, then duration, then task ID), and either bumps the loser to start right after the winner ends, or — if that would run past `day_end` — drops the loser into `unscheduled_tasks` instead.
4. **Report** — every resolution is appended to a plain-language log (`"Vet check-in call moved to 09:20-09:40 — lower priority than Morning walk (high)"`) that the UI shows the owner via `st.info()`.

Steps 2–4 repeat until either no conflicts remain or a **`max_attempts` guardrail** (default 3) is hit. That bound is deliberate: each attempt resolves exactly one conflict pair, so the loop's total work is capped by attempt count alone — no input can make it spin forever. The tradeoff is that resolution isn't guaranteed to be complete: if an owner has more independent conflicts than `max_attempts` allows, `build_resolved_plan()` returns whatever it managed to fix plus a plan that may still have conflicts in it, and the caller (`app.py`) runs `Scheduler.detect_conflicts()` one more time afterward to show whatever's left as warnings. The agent tries to finish the job; it doesn't pretend it always can.

## Setup Instructions

```bash
git clone <this-repo-url>
cd applied-ai-system-project

python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

pip install -r requirements.txt

streamlit run app.py            # opens the app in your browser
```

There's also a minimal CLI demo (`main.py`) that builds a sample owner/pets/tasks and prints the plan straight to the terminal, no browser needed:

```bash
python3 main.py
```

To run the test suite:

```bash
pytest                          # 41 tests
pytest --cov                    # with coverage
```

## Sample Interactions

These are real outputs from `pawpal_system.py`, not mocked — you can reproduce any of them by running the snippets against the classes directly (or by clicking through the equivalent flow in the Streamlit UI).

**1. Two pets, one conflict, resolved automatically**

Rex's high-priority 9am walk and Milo's low-priority 9am vet call both land on the same slot. `ScheduleAgent` bumps the lower-priority task and logs why:

```
Daily plan for Rex on 2026-08-09:
- 09:00-09:20: Morning walk (preferred_time=09:00)
Daily plan for Milo on 2026-08-09:
- 09:20-09:40: Vet check-in call (preferred_time=09:00)

Resolution log: ["Vet check-in call (t2) moved to 09:20-09:40 — lower priority than Morning walk (high)"]
Remaining conflicts: []
```

**2. A task that doesn't fit the remaining time budget**

Bella has a 15-minute walk and a 90-minute groom, but only a 30-minute window. The walk is scheduled; the groom is explicitly called out as unscheduled rather than silently dropped:

```
Daily plan for Bella on 2026-08-09:
- 08:00-08:15: Quick walk (priority=high, duration=15min)
Could not fit: Full groom
```

**3. Completing a recurring task spawns the next one**

Marking a daily "Feed" task complete doesn't just close it out — it creates tomorrow's occurrence automatically:

```
feed1 completion_status -> Completed
Spawned next occurrence: feed1-2026-08-10, due 2026-08-10, status Pending
```

## Design Decisions

- **One shared clock across an owner's pets, not one window per pet.** Early on, each pet got its own fresh `day_start`–`day_end` window, which implicitly assumed the owner could tend to every pet in parallel. Walking a single clock across pets in order is more honest about a one-caretaker household — at the cost of making pet order matter (whichever pet is scheduled first gets first claim on the day's early minutes).
- **Detect first, resolve second, as two separate methods.** `find_conflict_pairs()` (structured, for code to act on) and `detect_conflicts()` (strings, for a person to read) share the same overlap-finding logic but serve different consumers — `ScheduleAgent` needs the former, the UI needs the latter. Keeping them separate meant the agent could be added later without changing what the UI already displayed.
- **A bounded resolve loop instead of an unbounded or single-shot one.** Resolving *all* conflicts in one pass would require solving them jointly (what if fixing conflict A creates conflict B?); resolving with no attempt limit risks looping indefinitely on a pathological input. Capping at `max_attempts` and reporting the remainder was the simpler, safer middle ground — see [Agentic Workflow](#agentic-workflow).
- **Warn, don't hard-block, on remaining conflicts.** The scheduler doesn't know an owner's real-world capacity (a second person, a dog walker, etc.), so even after automatic resolution, anything still unresolved is surfaced as a warning rather than rejected outright — the owner always gets the final call.

## Testing Summary

`test_pawpal_system.py` has 41 tests, organized around each public method rather than each class:

- **What worked well:** treating `find_conflict_pairs`/`detect_conflicts` and `add_entry`/`remove_entry` as mirror-image pairs made it obvious when a test was missing — if one had 3 tests and its mirror had 0, that was a gap, not a coincidence.
- **What didn't work initially:** the original `sort_tasks` implementation sorted each pet's tasks independently and concatenated the results — it *looked* sorted (each per-pet chunk was internally in order) but wasn't a true global order across pets. It only surfaced once a test asserted on cross-pet order specifically, not per-pet order.
- **What I learned:** a passing test only proves the code matches what you last decided was correct — it doesn't verify the decision itself. Changing pets from independent windows to one shared clock silently broke a previously-passing test (`schedules[1]` moved from starting at `08:00` to `08:20`); the test wasn't wrong to fail, it was pinned to an assumption I'd since decided was unrealistic. Full write-up of what surprised me, and where AI collaboration helped or didn't, is in [`model_card.md`](model_card.md).

## Reflection

Building the agentic layer changed how I think about "correctness" for this kind of system: a scheduler that never produces conflicts isn't necessarily better than one that produces them and then *visibly, boundedly* fixes what it can. Getting the guardrail right — cap the number of fix attempts, always report what's left unresolved — mattered more than trying to make the resolver perfect. The `resolve_conflicts` project taught me to treat "does it terminate" and "is it correct" as separate questions to test for, not one.

*For the graded responsible-AI reflection — collaboration with AI, one helpful suggestion, one flawed one, and this system's limitations/biases — see [`model_card.md`](model_card.md).*
