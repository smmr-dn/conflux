from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Owner:
	owner_id: str
	first_name: str
	last_name: str
	phone_number: str
	address: str
	pets: list[Pet] = field(default_factory=list)

	def edit_pet(self, pet_id: str) -> None:
		"""Edit an existing pet by ID."""
		pass

	def add_pet(self, pet: Pet) -> None:
		"""Add a pet to this owner."""
		pass

	def get_pet(self, pet_id: str) -> None:
		"""Get a pet by ID."""
		pass

	def add_task(self, pet_id: str) -> None:
		"""Add a task to one of this owner's pets."""
		pass

	def schedule_task(self, pet_id: str) -> None:
		"""Schedule tasks for one of this owner's pets."""
		pass


@dataclass
class Pet:
	pet_id: str
	name: str
	breed: str
	weight: int
	colors: list[str] = field(default_factory=list)
	owner: Owner | None = None
	tasks: list[Task] = field(default_factory=list)

	def get_tasks(self, pet_id: str) -> list[Task]:
		"""Return tasks for the given pet ID."""
		pass


@dataclass
class Task:
	task_id: str
	task_type: str
	duration: int
	level_of_priority: int
	constraints: list[str] = field(default_factory=list)
	pet: Pet | None = None

	def assign_pet(self, pet_id: str) -> None:
		"""Assign this task to a pet by ID."""
		pass
