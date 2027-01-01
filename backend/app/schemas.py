"""The shape of the JSON the API accepts and returns. Bad input is rejected here."""

from datetime import date, time
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from .models import Role


def _plain_minutes(value: time) -> time:
    if value.tzinfo or value.second or value.microsecond:
        raise ValueError("use a plain HH:MM time")
    return value


ClockTime = Annotated[
    time,
    AfterValidator(_plain_minutes),
    PlainSerializer(lambda value: value.strftime("%H:%M"), return_type=str),
]


class _FromTable(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class _TimeRange(_FromTable):
    start_time: ClockTime
    end_time: ClockTime

    @model_validator(mode="after")
    def _ends_after_start(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class AvailabilityData(_TimeRange):
    weekday: int = Field(ge=0, le=6, description="0 is Monday, 6 is Sunday")


class TimeOffData(_FromTable):
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def _ends_on_or_after_start(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date can't be before start_date")
        return self


class EmployeeIn(_FromTable):
    name: str = Field(min_length=1, max_length=100)
    roles: list[Role] = Field(min_length=1)
    max_weekly_hours: float = Field(gt=0, le=80)
    availability: list[AvailabilityData] = []
    time_off: list[TimeOffData] = []


class EmployeeOut(EmployeeIn):
    id: int


class ShiftIn(_TimeRange):
    day: date
    role: Role
    employee_id: int | None = None


class ShiftOut(ShiftIn):
    id: int
    pinned: bool


class AssignIn(BaseModel):
    employee_id: int | None  # null empties the shift


class ProblemOut(_FromTable):
    kind: str
    message: str
    shift_ids: list[int]
    employee_id: int | None


class WeekOut(BaseModel):
    week_start: date
    shifts: list[ShiftOut]
    problems: list[ProblemOut]
    log: list[str] = []
