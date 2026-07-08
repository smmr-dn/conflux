from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
_TIME_FORMAT = "%H:%M"
_DATE_FORMAT = "%Y-%m-%d"
_RECURRENCE_ADVANCE = {"daily": timedelta(days=1), "weekly": timedelta(weeks=1)}


def _parse_time(value: str) -> datetime:
	return datetime.strptime(value, _TIME_FORMAT)


def _format_time(value: datetime) -> str:
	return value.strftime(_TIME_FORMAT)


@dataclass
class Owner:
	owner_id: str
	first_name: str
	last_name: str
	phone_number: str
	address: str
	pets: list[Pet] = field(default_factory=list)

	def edit_pet(self, pet_id: str, updated_pet: Pet) -> None:
		"""Edit an existing pet by ID."""
		for index, pet in enumerate(self.pets):
			if pet.pet_id == pet_id:
				updated_pet.owner = self
				self.pets[index] = updated_pet
				return
		raise ValueError(f"No pet with id {pet_id!r} for this owner")

	def add_pet(self, pet: Pet) -> None:
		"""Add a pet to this owner."""
		pet.owner = self
		self.pets.append(pet)

	def get_pet(self, pet_id: str) -> Pet | None:
		"""Get a pet by ID."""
		for pet in self.pets:
			if pet.pet_id == pet_id:
				return pet
		return None

	def add_task(self, pet_id: str, task: Task) -> None:
		"""Add a task to one of this owner's pets."""
		pet = self.get_pet(pet_id)
		if pet is None:
			raise ValueError(f"No pet with id {pet_id!r} for this owner")
		task.assign_pet(pet)

	def edit_task(self, pet_id: str, task_id: str, updated_task: Task) -> None:
		"""Edit an existing task on one of this owner's pets."""
		pet = self.get_pet(pet_id)
		if pet is None:
			raise ValueError(f"No pet with id {pet_id!r} for this owner")
		for index, task in enumerate(pet.tasks):
			if task.task_id == task_id:
				updated_task.pet = pet
				pet.tasks[index] = updated_task
				return
		raise ValueError(f"No task with id {task_id!r} for pet {pet_id!r}")

	def delete_task(self, pet_id: str, task_id: str) -> None:
		"""Delete a task from one of this owner's pets."""
		pet = self.get_pet(pet_id)
		if pet is None:
			raise ValueError(f"No pet with id {pet_id!r} for this owner")
		pet.tasks = [task for task in pet.tasks if task.task_id != task_id]


@dataclass
class Pet:
	pet_id: str
	name: str
	breed: str
	weight: int
	colors: list[str] = field(default_factory=list)
	owner: Owner | None = None
	tasks: list[Task] = field(default_factory=list)

	def get_tasks(self) -> list[Task]:
		"""Return tasks for this pet."""
		return list(self.tasks)


@dataclass
class Task:
	task_id: str
	task_type: str
	duration: int
	priority: str
	is_recurring: bool
	frequency: str
	completion_status: str
	constraints: list[str] = field(default_factory=list)
	pet: Pet | None = None
	due_date: str | None = None

	def assign_pet(self, pet: Pet) -> None:
		"""Assign this task to a pet."""
		if self.pet is not None:
			self.pet.tasks = [t for t in self.pet.tasks if t is not self]
		self.pet = pet
		if not any(t is self for t in pet.tasks):
			pet.tasks.append(self)

	def mark_complete(self) -> Task | None:
		"""Mark this task completed, spawning the next occurrence if it recurs daily/weekly."""
		self.completion_status = "Completed"
		return self._spawn_next_occurrence()

	def _spawn_next_occurrence(self) -> Task | None:
		if not self.is_recurring:
			return None
		advance = _RECURRENCE_ADVANCE.get(self.frequency.lower())
		if advance is None:
			return None

		base_date = datetime.strptime(self.due_date, _DATE_FORMAT) if self.due_date else datetime.now()
		next_date = base_date + advance

		next_task = Task(
			task_id=f"{self.task_id}-{next_date.strftime(_DATE_FORMAT)}",
			task_type=self.task_type,
			duration=self.duration,
			priority=self.priority,
			is_recurring=self.is_recurring,
			frequency=self.frequency,
			completion_status="Pending",
			constraints=list(self.constraints),
			due_date=next_date.strftime(_DATE_FORMAT),
		)
		if self.pet is not None:
			next_task.assign_pet(self.pet)
		return next_task


@dataclass
class Scheduler:
	day_start: str = "08:00"
	day_end: str = "21:00"

	def create_daily_plan(self, owner: Owner) -> list[DailySchedule]:
		"""Build a daily schedule per pet, sharing the scheduler's day window across the owner's pets in order."""
		available_minutes = int((_parse_time(self.day_end) - _parse_time(self.day_start)).total_seconds() // 60)
		if available_minutes <= 0:
			raise ValueError(f"day_end ({self.day_end!r}) must be after day_start ({self.day_start!r})")

		schedules: list[DailySchedule] = []
		remaining_minutes = available_minutes

		for pet in owner.pets:
			schedule = self._schedule_pet(pet, pet.get_tasks(), remaining_minutes)
			schedules.append(schedule)
			remaining_minutes -= schedule.total_minutes_used

		return schedules

	def _schedule_pet(self, pet: Pet, tasks: list[Task], available_minutes: int) -> DailySchedule:
		feasible = self.filter_by_constraints(tasks, available_minutes)
		feasible_ids = {id(task) for task in feasible}
		ordered = self.sort_tasks(feasible)

		entries: list[ScheduleEntry] = []
		unscheduled: list[Task] = [task for task in tasks if id(task) not in feasible_ids]
		minutes_used = 0
		clock = _parse_time(self.day_start)

		for task in ordered:
			if minutes_used + task.duration > available_minutes:
				unscheduled.append(task)
				continue

			start = clock
			end = start + timedelta(minutes=task.duration)

			entries.append(
				ScheduleEntry(
					task=task,
					start_time=_format_time(start),
					end_time=_format_time(end),
					reason_selected=f"priority={task.priority}, duration={task.duration}min",
				)
			)
			minutes_used += task.duration
			clock = end

		date_str = datetime.now().strftime("%Y-%m-%d")
		return DailySchedule(
			schedule_id=f"{pet.pet_id}-{date_str}",
			date=date_str,
			pet=pet,
			entries=entries,
			total_minutes_used=minutes_used,
			remaining_minutes=available_minutes - minutes_used,
			unscheduled_tasks=unscheduled,
		)

	def sort_tasks(self, tasks: list[Task]) -> list[Task]:
		"""Sort tasks by scheduling priority."""
		return sorted(
			tasks,
			key=lambda task: (
				_PRIORITY_ORDER.get(task.priority.lower(), len(_PRIORITY_ORDER)),
				task.duration,
			),
		)

	def filter_by_constraints(self, tasks: list[Task], available_minutes: int) -> list[Task]:
		"""Filter tasks that fit within the available minutes and their constraints."""
		return [
			task
			for task in tasks
			if task.completion_status.lower() != "completed" and task.duration <= available_minutes
		]

	def explain_plan(self, schedule: DailySchedule) -> str:
		"""Return a human-readable explanation of the schedule."""
		pet_name = schedule.pet.name if schedule.pet else "this pet"

		if not schedule.entries:
			return f"No tasks scheduled for {pet_name} on {schedule.date}."

		lines = [f"Daily plan for {pet_name} on {schedule.date}:"]
		for entry in schedule.entries:
			task_type = entry.task.task_type if entry.task else "unknown task"
			lines.append(f"- {entry.start_time}-{entry.end_time}: {task_type} ({entry.reason_selected})")

		if schedule.unscheduled_tasks:
			skipped = ", ".join(task.task_type for task in schedule.unscheduled_tasks)
			lines.append(f"Could not fit: {skipped}")

		return "\n".join(lines)


@dataclass
class DailySchedule:
	schedule_id: str
	date: str
	pet: Pet | None = None
	entries: list[ScheduleEntry] = field(default_factory=list)
	total_minutes_used: int = 0
	remaining_minutes: int = 0
	unscheduled_tasks: list[Task] = field(default_factory=list)

	def add_entry(self, entry: ScheduleEntry) -> None:
		"""Add a schedule entry to this daily schedule."""
		self.entries.append(entry)
		duration = entry.task.duration if entry.task else 0
		self.total_minutes_used += duration
		self.remaining_minutes = max(0, self.remaining_minutes - duration)
		self.unscheduled_tasks = [task for task in self.unscheduled_tasks if task is not entry.task]


@dataclass
class ScheduleEntry:
	task: Task | None
	start_time: str
	end_time: str
	reason_selected: str
