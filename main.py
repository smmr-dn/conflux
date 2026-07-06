from pawpal_system import Owner, Pet, Task, Scheduler

pet1 = Pet(pet_id="1", name="Buddy", breed="Golden Retriever", weight=30, colors=["golden"])
pet2 = Pet(pet_id="2", name="Mittens", breed="Tabby Cat", weight=10, colors=["brown", "black"])

owner = Owner(owner_id="1", first_name="John", last_name="Doe", phone_number="123-456-7890", address="123 Main St", pets = [pet1, pet2])

task1 = Task(task_id="1", task_type="walk", duration=30, priority="high", is_recurring=True, frequency="daily", completion_status="pending")
task2 = Task(task_id="2", task_type="feed", duration=15, priority="medium", is_recurring=True, frequency="daily", completion_status="pending")
task3 = Task(task_id="3", task_type="vet visit", duration=60, priority="low", is_recurring=False, frequency="", completion_status="pending")
task4 = Task(task_id="4", task_type="grooming", duration=20, priority="medium", is_recurring=False, frequency="", completion_status="pending")
task5 = Task(task_id="5", task_type="litter box cleaning", duration=10, priority="high", is_recurring=True, frequency="daily", completion_status="pending")
task6 = Task(task_id="6", task_type="playtime", duration=15, priority="low", is_recurring=True, frequency="daily", completion_status="pending")

owner.add_task(pet_id="1", task=task1)
owner.add_task(pet_id="1", task=task3)
owner.add_task(pet_id="1", task=task4)
owner.add_task(pet_id="2", task=task2)
owner.add_task(pet_id="2", task=task5)
owner.add_task(pet_id="2", task=task6)

scheduler = Scheduler(day_start="08:00", day_end="21:00")  # daily window shared across owner's pets
today_schedules = scheduler.create_daily_plan(owner)

for schedule in today_schedules:
	print(scheduler.explain_plan(schedule))
