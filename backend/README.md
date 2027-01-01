# Conflux café backend

The Python half of the shift scheduling app. It stores staff and shifts, fills in
the week, and answers requests from the React app (coming next).

## Run it

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

python -m app.seed              # sample café: 8 staff, 42 empty shifts this week
uvicorn app.main:app --reload   # then open http://localhost:8000/docs
pytest
```

`/docs` is a page where you can try every request by hand. Open
`POST /weeks/{day}/generate`, press "Try it out", enter today's date, and run it.
To start over, delete `conflux.db` and seed again.

## Follow one request

This is what happens when a manager presses "Generate schedule":

1. React sends `POST /weeks/2027-01-04/generate`.
2. `main.py` matches that address to the `generate` function.
3. `week.py` loads that week's shifts and all staff from the database.
4. `scheduler.py` decides who works when. It knows nothing about the web or the database.
5. `week.py` saves the result.
6. `schemas.py` turns it into JSON, and React draws it on the screen.

Steps 1 and 6 are where React meets Python. React never touches the database.

## Files

| File | Job |
| --- | --- |
| `app/scheduler.py` | The rules, and the plan, check, fix and report loop |
| `app/week.py` | Moves data between the database and the scheduler |
| `app/main.py` | The list of requests the API answers |
| `app/schemas.py` | What the JSON looks like, and what input is rejected |
| `app/models.py` | The database tables |
| `app/db.py` | The database connection |
| `app/seed.py` | The sample café |

## Rules

Nobody is scheduled for a role they aren't trained in, outside their availability,
on a day off, in two places at once, or over their weekly hours. When several people
could take a shift, it goes to whoever has used the smallest share of their hours.

A shift the manager assigns by hand is "pinned". Generating never changes it, but any
rule it breaks is listed in the week's `problems`.

## Not here yet

There is no login, so don't put this online with real staff data. Shifts can't run
past midnight.
