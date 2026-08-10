from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
_STATUS_ORDER = {"pending": 0, "in progress": 1, "completed": 2}
SORT_KEYS = ("priority", "preferred_time", "status")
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
	preferred_time: str | None = None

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
			preferred_time=self.preferred_time,
		)
		if self.pet is not None:
			next_task.assign_pet(self.pet)
		return next_task


@dataclass
class Scheduler:
	day_start: str = "08:00"
	day_end: str = "21:00"

	def create_daily_plan(self, owner: Owner) -> list[DailySchedule]:
		"""Build a daily schedule per pet, walking a single clock across the owner's pets in
		order: one caretaker, one day, so the second pet's tasks pick up where the first
		pet's left off rather than re-starting at day_start with a smaller budget."""
		available_minutes = int((_parse_time(self.day_end) - _parse_time(self.day_start)).total_seconds() // 60)
		if available_minutes <= 0:
			raise ValueError(f"day_end ({self.day_end!r}) must be after day_start ({self.day_start!r})")

		schedules: list[DailySchedule] = []
		remaining_minutes = available_minutes

		for pet in owner.pets:
			elapsed_minutes = available_minutes - remaining_minutes
			schedule = self._schedule_pet(pet, pet.get_tasks(), remaining_minutes, elapsed_minutes)
			schedules.append(schedule)
			remaining_minutes -= schedule.total_minutes_used

		return schedules

	def _schedule_pet(self, pet: Pet, tasks: list[Task], available_minutes: int, elapsed_minutes: int = 0) -> DailySchedule:
		active_tasks = [task for task in tasks if task.completion_status.lower() != "completed"]
		feasible = self.filter_by_constraints(active_tasks, available_minutes)
		feasible_ids = {id(task) for task in feasible}
		unscheduled: list[Task] = [task for task in active_tasks if id(task) not in feasible_ids]

		pinned: list[tuple[datetime, Task]] = sorted(
			(
				(start, task)
				for task in feasible
				if (start := self._preferred_start(task)) is not None
			),
			key=lambda pair: pair[0],
		)
		unpinned = self.sort_tasks([task for task in feasible if self._preferred_start(task) is None])

		entries: list[ScheduleEntry] = []
		minutes_used = 0
		clock = _parse_time(self.day_start) + timedelta(minutes=elapsed_minutes)

		for start, task in pinned:
			if minutes_used + task.duration > available_minutes:
				unscheduled.append(task)
				continue

			end = start + timedelta(minutes=task.duration)

			entries.append(
				ScheduleEntry(
					task=task,
					start_time=_format_time(start),
					end_time=_format_time(end),
					reason_selected=f"preferred_time={task.preferred_time}",
				)
			)
			minutes_used += task.duration

		for task in unpinned:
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

		entries.sort(key=lambda entry: _parse_time(entry.start_time))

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

	@staticmethod
	def _preferred_start(task: Task) -> datetime | None:
		if not task.preferred_time:
			return None
		try:
			return _parse_time(task.preferred_time)
		except ValueError:
			return None

	def detect_conflicts(self, schedules: list[DailySchedule]) -> list[str]:
		warnings: list[str] = []
		conflict_pairs = self.find_conflict_pairs(schedules)

		for (schedule_a, entry_a, schedule_b, entry_b) in conflict_pairs:
			warnings.append(self._conflict_message(schedule_a, entry_a, schedule_b, entry_b))

		return warnings

	def find_conflict_pairs(self, schedules: list[DailySchedule]) -> list[tuple[DailySchedule, ScheduleEntry, DailySchedule, ScheduleEntry]]:
		slots = [(schedule, entry) for schedule in schedules for entry in schedule.entries]

		if(len(slots) == 0):
			return [] 

		conflict_pairs = []
		
		for index, (schedule_a, entry_a) in enumerate(slots):
			for schedule_b, entry_b in slots[index + 1 :]:
				if schedule_a.date != schedule_b.date:
					continue
				if self._entries_overlap(entry_a, entry_b):
					conflict_pairs.append((schedule_a, entry_a, schedule_b, entry_b))

		return conflict_pairs


	@staticmethod
	def _entries_overlap(a: ScheduleEntry, b: ScheduleEntry) -> bool:
		start_a, end_a = _parse_time(a.start_time), _parse_time(a.end_time)
		start_b, end_b = _parse_time(b.start_time), _parse_time(b.end_time)
		return start_a < end_b and start_b < end_a

	@staticmethod
	def _conflict_message(schedule_a: DailySchedule, entry_a: ScheduleEntry, schedule_b: DailySchedule, entry_b: ScheduleEntry) -> str:
		pet_a = schedule_a.pet.name if schedule_a.pet else "a pet"
		pet_b = schedule_b.pet.name if schedule_b.pet else "a pet"
		task_a = entry_a.task.task_type if entry_a.task else "task"
		task_b = entry_b.task.task_type if entry_b.task else "task"
		scope = "same pet" if schedule_a.pet is not None and schedule_a.pet is schedule_b.pet else "different pets"
		return (
			f"Conflict ({scope}): {pet_a}'s {task_a} ({entry_a.start_time}-{entry_a.end_time}) "
			f"overlaps with {pet_b}'s {task_b} ({entry_b.start_time}-{entry_b.end_time})"
		)

	def sort_tasks(self, tasks: list[Task], by: str = "priority") -> list[Task]:
		"""Sort tasks by 'priority' (default), 'preferred_time', or 'status'."""
		if by == "preferred_time":
			return sorted(tasks, key=self._preferred_time_sort_key)
		if by == "status":
			return sorted(tasks, key=self._status_sort_key)
		return sorted(tasks, key=self._priority_sort_key)

	@staticmethod
	def _priority_sort_key(task: Task) -> tuple[int, int]:
		return (_PRIORITY_ORDER.get(task.priority.lower(), len(_PRIORITY_ORDER)), task.duration)

	def _preferred_time_sort_key(self, task: Task) -> tuple[int, datetime]:
		start = self._preferred_start(task)
		return (0, start) if start is not None else (1, datetime.max)

	@staticmethod
	def _status_sort_key(task: Task) -> tuple[int, str]:
		status = task.completion_status.lower()
		return (_STATUS_ORDER.get(status, len(_STATUS_ORDER)), status)

	def filter_by_constraints(self, tasks: list[Task], available_minutes: int) -> list[Task]:
		"""Filter tasks that fit within the available minutes and their constraints."""
		return [task for task in tasks if task.duration <= available_minutes]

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
class ScheduleAgent:
	scheduler: Scheduler

	def build_resolved_plan(self, owner: Owner, max_attempts=3) -> tuple[list[DailySchedule], list[str]]:
		plans = self.scheduler.create_daily_plan(owner)
		structured_conflicts = self.scheduler.find_conflict_pairs(plans)
		log: list[str] = []

		if not structured_conflicts:
			return plans, log

		attempts = 0

		while structured_conflicts and attempts < max_attempts:
			self.resolve_conflicts(structured_conflicts[0], log)
			structured_conflicts = self.scheduler.find_conflict_pairs(plans)
			attempts += 1

		return plans, log


	def resolve_conflicts(self, conflict_pair: tuple[DailySchedule, ScheduleEntry, DailySchedule, ScheduleEntry], log: list[str]) -> None:
		(schedule_a, entry_a, schedule_b, entry_b)  = conflict_pair

		if not entry_a.task or not entry_b.task:
			return

		resolution_key_a = self._resolution_key(entry_a.task)
		resolution_key_b = self._resolution_key(entry_b.task)

		winner_entry = entry_a if resolution_key_a < resolution_key_b else entry_b
		loser_entry = entry_b if resolution_key_a < resolution_key_b else entry_a

		if not loser_entry.task or not winner_entry.task:
			return

		new_start = _parse_time(winner_entry.end_time)
		new_end = new_start + timedelta(minutes=loser_entry.task.duration)

		if new_end > _parse_time(self.scheduler.day_end):
			loser_schedule = schedule_a if loser_entry is entry_a else schedule_b
			loser_schedule.remove_entry(loser_entry)
			log.append(
            	f"{loser_entry.task.task_type} ({loser_entry.task.task_id}) couldn't be fit after "
            	f"{winner_entry.task.task_type} — moved to unscheduled"
        	)

		else:
			loser_entry.start_time = _format_time(new_start)
			loser_entry.end_time = _format_time(new_end)
			log.append(
            	f"{loser_entry.task.task_type} ({loser_entry.task.task_id}) moved to "
            	f"{_format_time(new_start)}-{_format_time(new_end)} — lower priority than "
            	f"{winner_entry.task.task_type} ({winner_entry.task.priority})"
        	)


	def _resolution_key(self, task: Task):
		return (
			_PRIORITY_ORDER.get(task.priority.lower(), len(_PRIORITY_ORDER)),
			0 if task.preferred_time else 1,
			task.duration,
			task.task_id,
		)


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

	def remove_entry(self, entry: ScheduleEntry) -> None:
		"""Remove a schedule entry, returning its task to unscheduled_tasks. Mirrors add_entry."""
		self.entries = [e for e in self.entries if e is not entry]
		duration = entry.task.duration if entry.task else 0
		self.total_minutes_used = max(0, self.total_minutes_used - duration)
		self.remaining_minutes += duration

		if entry.task is not None and not any(t is entry.task for t in self.unscheduled_tasks):
			self.unscheduled_tasks.append(entry.task)

@dataclass
class ScheduleEntry:
	task: Task | None
	start_time: str
	end_time: str
	reason_selected: str
