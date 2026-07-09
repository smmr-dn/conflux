# PawPal+ (Module 2 Project)

You are building **PawPal+**, a Streamlit app that helps a pet owner plan care tasks for their pet.

## Scenario

A busy pet owner needs help staying consistent with pet care. They want an assistant that can:

- Track pet care tasks (walks, feeding, meds, enrichment, grooming, etc.)
- Consider constraints (time available, priority, owner preferences)
- Produce a daily plan and explain why it chose that plan

Your job is to design the system first (UML), then implement the logic in Python, then connect it to the Streamlit UI.

## What you will build

Your final app should:

- Let a user enter basic owner + pet info
- Let a user add/edit tasks (duration + priority at minimum)
- Generate a daily schedule/plan based on constraints and priorities
- Display the plan clearly (and ideally explain the reasoning)
- Include tests for the most important scheduling behaviors

## Getting started

### Setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Suggested workflow

1. Read the scenario carefully and identify requirements and edge cases.
2. Draft a UML diagram (classes, attributes, methods, relationships).
3. Convert UML into Python class stubs (no logic yet).
4. Implement scheduling logic in small increments.
5. Add tests to verify key behaviors.
6. Connect your logic to the Streamlit UI in `app.py`.
7. Refine UML so it matches what you actually built.

## 🖥️ Sample Output

![alt text](sample_output.png)

## 🧪 Testing PawPal+

```bash
# Run the full test suite:
pytest

# Run with coverage:
pytest --cov
```

![alt text](test_output.png)

## 📐 Smarter Scheduling

| Feature | Method(s) | Notes |
|---------|-----------|-------|
| Task sorting | `Scheduler.sort_tasks(tasks, by=...)` | Sorts by `"priority"` (default, then duration as tiebreaker), `"preferred_time"` (chronological, unset times last), or `"status"` (Pending before Completed) |
| Filtering | `Scheduler.filter_by_constraints`, `Scheduler._schedule_pet` | Completed tasks are dropped before scheduling entirely; remaining tasks that don't fit the pet's remaining time budget land in `unscheduled_tasks` instead of being silently dropped |
| Conflict handling | `Scheduler.detect_conflicts(schedules)` | Compares every pair of scheduled entries for overlapping time ranges, same pet or across pets, and returns human-readable warning strings instead of raising |
| Recurring tasks | `Task.mark_complete()` | Marking a `"daily"` or `"weekly"` task complete automatically spawns the next occurrence (same pet, priority, preferred time) as a new `Pending` task |

## 📸 Demo Walkthrough

Describe your app in numbered steps so a reader can follow along without watching a video:

1. Click "+Add owner" and fill in necessary owner's information
2. Click "+Add pet" and fill in necessary pet's information. Multiple pets are allowed.
3. Click "+Add task" and fill in necessary task information.
4. Each task and pet can be edited, deleted or marked as complete.
5. Click "Generate schedule" to see the daily schedule for each pet.
