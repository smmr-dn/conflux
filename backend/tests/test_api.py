from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.db import get_session
from app.main import app
from app.seed import seed

MONDAY = "2027-01-04"


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture
def client(engine):
    def session():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_session] = session
    yield TestClient(app)  # not used as a context manager, so the real database is never opened
    app.dependency_overrides.clear()


def person(**changes):
    return {
        "name": "Maya",
        "roles": ["barista"],
        "max_weekly_hours": 20,
        "availability": [{"weekday": 0, "start_time": "08:00", "end_time": "16:00"}],
        "time_off": [],
        **changes,
    }


def shift(**changes):
    return {"day": MONDAY, "start_time": "08:00", "end_time": "12:00", "role": "barista", **changes}


def test_add_edit_and_delete_an_employee(client):
    created = client.post("/employees", json=person())
    assert created.status_code == 201
    assert created.json() == {"id": 1, **person()}

    edited = person(name="Maya R", availability=[], time_off=[{"start_date": MONDAY, "end_date": MONDAY}])
    assert client.put("/employees/1", json=edited).status_code == 200
    assert client.get("/employees").json() == [{"id": 1, **edited}]

    assert client.delete("/employees/1").status_code == 204
    assert client.get("/employees").json() == []


@pytest.mark.parametrize(
    "bad",
    [
        {"roles": ["astronaut"]},
        {"roles": []},
        {"name": ""},
        {"max_weekly_hours": 0},
        {"availability": [{"weekday": 0, "start_time": "16:00", "end_time": "08:00"}]},
        {"time_off": [{"start_date": "2027-01-05", "end_date": "2027-01-04"}]},
    ],
)
def test_rejects_bad_employees(client, bad):
    assert client.post("/employees", json=person(**bad)).status_code == 422


def test_generate_fills_the_week_and_saves_it(client):
    client.post("/employees", json=person())
    client.post("/shifts", json=shift())
    week = client.post(f"/weeks/{MONDAY}/generate").json()
    assert week["shifts"][0]["employee_id"] == 1
    assert week["problems"] == []
    assert len(week["log"]) == 1
    saved = client.get("/weeks/2027-01-10").json()  # the Sunday of the same week
    assert saved["week_start"] == MONDAY
    assert saved["shifts"] == week["shifts"]


def test_hand_assignment_is_kept_and_its_problem_is_reported(client):
    client.post("/employees", json=person(roles=["cashier"]))
    client.post("/employees", json=person(name="Sam"))
    client.post("/shifts", json=shift())
    assert client.put("/shifts/1/employee", json={"employee_id": 1}).json()["pinned"] is True
    week = client.post(f"/weeks/{MONDAY}/generate").json()
    assert week["shifts"][0]["employee_id"] == 1
    assert [p["kind"] for p in week["problems"]] == ["wrong_role"]

    assert client.put("/shifts/1/employee", json={"employee_id": None}).json()["pinned"] is False
    assert client.post(f"/weeks/{MONDAY}/generate").json()["shifts"][0]["employee_id"] == 2


def test_deleting_an_employee_empties_their_shifts(client):
    client.post("/employees", json=person())
    client.post("/shifts", json=shift(employee_id=1))
    client.delete("/employees/1")
    saved = client.get(f"/weeks/{MONDAY}").json()["shifts"][0]
    assert (saved["employee_id"], saved["pinned"]) == (None, False)


def test_missing_rows_return_404(client):
    assert client.put("/employees/9", json=person()).status_code == 404
    assert client.delete("/shifts/9").status_code == 404
    assert client.post("/shifts", json=shift(employee_id=9)).status_code == 404


def test_sample_cafe_schedules_well(client, engine):
    with Session(engine) as db:
        seed(db, date(2027, 1, 4))
    week = client.post(f"/weeks/{MONDAY}/generate").json()
    assert len(week["shifts"]) == 42
    # Diego is off on Wednesday and the only other cook can't work that day.
    assert [p["kind"] for p in week["problems"]] == ["unfilled"]
    assert "Wed 07:00-13:00 kitchen" in week["problems"][0]["message"]
