from datetime import datetime

import streamlit as st

from pawpal_system import Owner, Pet, Task, Scheduler, ScheduleAgent, SORT_KEYS

SORT_LABELS = {"priority": "Priority", "preferred_time": "Preferred Time", "status": "Completion Status"}

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")


def _is_valid_time(value: str) -> bool:
    """Check that value parses as an HH:MM time."""
    try:
        datetime.strptime(value, "%H:%M")
        return True
    except ValueError:
        return False


def init_state() -> None:
    """Set up default session state containers."""
    st.session_state.setdefault("owners", [])
    st.session_state.setdefault("selected_owner_id", None)
    st.session_state.setdefault("selected_pet_id", None)
    st.session_state.setdefault("tasks_by_pet", {})
    st.session_state.setdefault("day_start", "08:00")
    st.session_state.setdefault("day_end", "21:00")
    st.session_state.setdefault("schedules", None)


def get_selected_owner() -> Owner | None:
    """Return the currently active owner, if any."""
    for owner in st.session_state.owners:
        if owner.owner_id == st.session_state.selected_owner_id:
            return owner
    return None


@st.dialog("Add owner")
def add_owner_dialog() -> None:
    first_name = st.text_input("First name")
    last_name = st.text_input("Last name")
    phone = st.text_input("Phone number")
    address = st.text_input("Address")
    if st.button("Save"):
        if not first_name or not last_name:
            st.error("First name and last name are required.")
        else:
            owner_id = f"owner-{len(st.session_state.owners) + 1}"
            owner = Owner(owner_id=owner_id, first_name=first_name, last_name=last_name, phone_number=phone, address=address)
            st.session_state.owners.append(owner)
            st.session_state.selected_owner_id = owner_id
            st.rerun()


def render_sidebar() -> None:
    """Global settings: the daily scheduling window and saved owners."""
    with st.sidebar:
        st.header("Daily Window")
        st.session_state.day_start = st.text_input("Day start", value=st.session_state.day_start)
        st.session_state.day_end = st.text_input("Day end", value=st.session_state.day_end)
        st.caption("Used when generating the schedule.")

        st.divider()
        st.header("Owners")

        if st.session_state.owners:
            owner_ids = [owner.owner_id for owner in st.session_state.owners]
            names = {owner.owner_id: f"{owner.first_name} {owner.last_name}" for owner in st.session_state.owners}
            current_index = (
                owner_ids.index(st.session_state.selected_owner_id)
                if st.session_state.selected_owner_id in owner_ids
                else 0
            )
            st.session_state.selected_owner_id = st.radio(
                "Stored owners",
                options=owner_ids,
                format_func=lambda owner_id: names[owner_id],
                index=current_index,
                label_visibility="collapsed",
            )
        else:
            st.caption("No owners yet.")

        if st.button("+ Add owner"):
            add_owner_dialog()


def render_owner_section(owner: Owner) -> None:
    """Show contact details for the active owner."""
    st.subheader("Owner Info")
    st.write("Phone number: " + owner.phone_number)
    st.write("Address: " + owner.address)


@st.dialog("Add pet")
def add_pet_dialog(owner: Owner) -> None:
    name = st.text_input("Pet name")
    breed = st.text_input("Breed")
    weight = st.number_input("Weight (lbs)", min_value=1, max_value=200, value=20)
    colors = st.pills(
        "Colors",
        options=["Black", "White", "Brown", "Golden", "Gray", "Orange", "Cream", "Spotted", "Brindle"],
        selection_mode="multi",
    )
    if st.button("Save"):
        if not name:
            st.error("Pet name is required.")
        else:
            pet_id = f"{owner.owner_id}-pet-{len(owner.pets) + 1}"
            pet = Pet(pet_id=pet_id, name=name, breed=breed, weight=weight, colors=colors or [])
            owner.add_pet(pet)
            st.session_state.tasks_by_pet.setdefault(pet_id, [])
            st.session_state.selected_pet_id = pet_id
            st.rerun()


@st.dialog("Edit pet")
def edit_pet_dialog(owner: Owner, pet_id: str) -> None:
    existing = next(p for p in owner.pets if p.pet_id == pet_id)
    name = st.text_input("Pet name", value=existing.name)
    breed = st.text_input("Breed", value=existing.breed)
    weight = st.number_input("Weight (lbs)", min_value=1, max_value=200, value=existing.weight)
    colors = st.pills(
        "Colors",
        options=["Black", "White", "Brown", "Golden", "Gray", "Orange", "Cream", "Spotted", "Brindle"],
        selection_mode="multi",
        default=existing.colors,
    )
    if st.button("Save"):
        if not name:
            st.error("Pet name is required.")
        else:
            updated_pet = Pet(pet_id=pet_id, name=name, breed=breed, weight=int(weight), colors=colors or [])
            for task in list(existing.tasks):
                task.assign_pet(updated_pet)
            owner.edit_pet(pet_id, updated_pet)
            st.rerun()


def render_pet_section(owner: Owner) -> None:
    """List the active owner's pets, add new ones via a dialog, and pick which one tasks apply to."""
    st.subheader("Pets")

    if st.button("+ Add pet"):
        add_pet_dialog(owner)

    if not owner.pets:
        st.info("No pets yet. Add one above.")
        return

    event = st.dataframe(
        [
            {"Name": pet.name, "Breed": pet.breed, "Weight": pet.weight, "Colors": ", ".join(pet.colors)}
            for pet in owner.pets
        ],
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
    )

    selected_rows = event.get("selection", {}).get("rows", []) if event else []
    if not selected_rows:
        st.caption("Select a row above to edit a pet.")
        return

    pet = owner.pets[selected_rows[0]]
    if st.button("Edit pet", key=f"edit-pet-{pet.pet_id}"):
        edit_pet_dialog(owner, pet.pet_id)


@st.dialog("Add task")
def add_task_dialog(owner: Owner) -> None:
    pet_options = {p.pet_id: p.name for p in owner.pets}
    pet_id = st.selectbox(
        "Pet",
        options=list(pet_options.keys()),
        format_func=lambda pid: pet_options[pid],
    )
    pet = next(p for p in owner.pets if p.pet_id == pet_id)

    task_type = st.text_input("Task type", value="Walk")
    duration = st.number_input("Duration (minutes)", min_value=1, max_value=240, value=20)
    priority = st.selectbox("Priority", ["Low", "Medium", "High"], index=2)
    is_recurring = st.checkbox("Recurring")
    frequency = ""
    if is_recurring:
        frequency = st.selectbox("Frequency", ["Daily", "Weekly", "Monthly"])

    preferred_time = st.text_input("Preferred time (HH:MM, optional)")
    constraints = st.text_input("Constraints (comma-separated)")
    
    if st.button("Save"):
        if not task_type:
            st.error("Task type is required.")
        elif preferred_time and not _is_valid_time(preferred_time):
            st.error("Preferred time must be in HH:MM format (e.g. 09:00).")
        else:
            existing = st.session_state.tasks_by_pet[pet_id]
            task_id = f"{pet_id}-task-{len(existing) + 1}"
            task = Task(
                task_id=task_id,
                task_type=task_type,
                duration=int(duration),
                priority=priority,
                is_recurring=is_recurring,
                frequency=frequency if is_recurring else "",
                completion_status="Pending",
                constraints=[c.strip() for c in constraints.split(",") if c.strip()],
                preferred_time=preferred_time or None,
            )
            task.assign_pet(pet)
            existing.append(task)
            st.rerun()


@st.dialog("Edit task")
def edit_task_dialog(owner: Owner, pet_id: str, task_id: str) -> None:
    existing = next(t for t in st.session_state.tasks_by_pet[pet_id] if t.task_id == task_id)
    priority_options = ["Low", "Medium", "High"]
    frequency_options = ["Daily", "Weekly", "Monthly"]

    task_type = st.text_input("Task type", value=existing.task_type) or ""
    duration = st.number_input("Duration (minutes)", min_value=1, max_value=240, value=existing.duration)
    priority = st.selectbox(
        "Priority",
        priority_options,
        index=priority_options.index(existing.priority) if existing.priority in priority_options else 2,
    )
    is_recurring = st.checkbox("Recurring", value=existing.is_recurring)
    frequency = st.selectbox(
        "Frequency",
        frequency_options,
        index=frequency_options.index(existing.frequency) if existing.frequency in frequency_options else 0,
    )
    constraints = st.text_input("Constraints (comma-separated)", value=", ".join(existing.constraints))
    preferred_time = st.text_input("Preferred time (HH:MM, optional)", value=existing.preferred_time or "")
    if st.button("Save"):
        if not task_type:
            st.error("Task type is required.")
        elif preferred_time and not _is_valid_time(preferred_time):
            st.error("Preferred time must be in HH:MM format (e.g. 09:00).")
        else:
            updated_task = Task(
                task_id=task_id,
                task_type=task_type,
                duration=int(duration),
                priority=priority,
                is_recurring=is_recurring,
                frequency=frequency if is_recurring else "",
                completion_status=existing.completion_status,
                constraints=[c.strip() for c in constraints.split(",") if c.strip()],
                preferred_time=preferred_time or None,
            )
            owner.edit_task(pet_id, task_id, updated_task)
            st.session_state.tasks_by_pet[pet_id] = [
                updated_task if t.task_id == task_id else t for t in st.session_state.tasks_by_pet[pet_id]
            ]
            st.rerun()


def render_task_section(owner: Owner) -> None:
    """List tasks across all of the owner's pets, filterable by pet, and add new ones via a dialog."""
    st.subheader("Tasks")

    if not owner.pets:
        st.info("Add a pet first.")
        return
    
    pet_options = {p.pet_id: p.name for p in owner.pets}

    filter_pet_ids = st.multiselect(
        "Filter by pet",
        options=list(pet_options.keys()),
        default=list(pet_options.keys()),
        format_func=lambda pet_id: pet_options[pet_id],
    )

    active_pet_ids = filter_pet_ids or list(pet_options.keys())
    filtered_tasks = [
        (p, t)
        for p in owner.pets
        if p.pet_id in active_pet_ids
        for t in st.session_state.tasks_by_pet.get(p.pet_id, [])
    ]

    st.session_state.setdefault("task_sort_by", "priority")

    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col1:
        if st.button("+ Add task"):
            add_task_dialog(owner)
    with col2:
        sort_label = st.selectbox(
            "Sort by",
            options=[SORT_LABELS[key] for key in SORT_KEYS],
            index=SORT_KEYS.index(st.session_state.task_sort_by),
            label_visibility="collapsed",
        )
    with col3:
        if st.button("Sort tasks"):
            st.session_state.task_sort_by = next(key for key in SORT_KEYS if SORT_LABELS[key] == sort_label)
            st.rerun()

    if not filtered_tasks:
        st.info("No tasks yet.")
        return

    # Sort the flattened cross-pet list directly, rather than sorting each pet's
    # tasks independently and concatenating (which doesn't yield a single global order).
    scheduler = Scheduler(day_start=st.session_state.day_start, day_end=st.session_state.day_end)
    sorted_tasks = scheduler.sort_tasks([t for _, t in filtered_tasks], by=st.session_state.task_sort_by)
    order = {id(t): index for index, t in enumerate(sorted_tasks)}
    filtered_tasks = sorted(filtered_tasks, key=lambda pt: order[id(pt[1])])

    table_rows = [
        {
            "Pet": p.name,
            "Task Type": t.task_type,
            "Duration (min)": t.duration,
            "Priority": t.priority,
            "Recurring": t.is_recurring,
            "Frequency": t.frequency,
            "Preferred Time": t.preferred_time or "",
            "Status": t.completion_status,
            "Constraints": ", ".join(t.constraints),
        }
        for p, t in filtered_tasks
    ]

    event = st.dataframe(
        table_rows,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
    )

    selected_rows = event.get("selection", {}).get("rows", []) if event else []
    if not selected_rows:
        st.caption("Select a row above to complete, edit, or delete a task.")
        return

    p, t = filtered_tasks[selected_rows[0]]
    is_completed = t.completion_status.lower() == "completed"
    action_cols = st.columns([2, 1, 1, 1])
    action_cols[0].markdown(f"**Selected:** {t.task_type} for {p.name}")
    if action_cols[1].button("Complete", key=f"complete-{t.task_id}", disabled=is_completed):
        next_task = t.mark_complete()
        if next_task is not None:
            st.session_state.tasks_by_pet[p.pet_id].append(next_task)
        st.rerun()
    if action_cols[2].button("Edit", key=f"edit-{t.task_id}"):
        edit_task_dialog(owner, p.pet_id, t.task_id)
    if action_cols[3].button("Delete", key=f"delete-{t.task_id}"):
        owner.delete_task(p.pet_id, t.task_id)
        st.session_state.tasks_by_pet[p.pet_id] = [
            x for x in st.session_state.tasks_by_pet[p.pet_id] if x.task_id != t.task_id
        ]
        st.rerun()


def render_calendar(schedule) -> None:
    """Render one pet's DailySchedule as a table of scheduled entries."""
    st.dataframe(
        [
            {
                "Start": entry.start_time,
                "End": entry.end_time,
                "Task": entry.task.task_type if entry.task else "task",
                "Priority": entry.task.priority if entry.task else "",
                "Duration": entry.task.duration if entry.task else "",
            }
            for entry in schedule.entries
        ],
        use_container_width=True,
        hide_index=True,
    )


def render_schedule_section(owner: Owner) -> None:
    """Build a daily plan for each of the owner's pets and display it as a calendar."""
    st.subheader("Build Schedule")
    st.caption("Builds a daily plan for each pet within the sidebar's day window.")

    scheduler = Scheduler(day_start=st.session_state.day_start, day_end=st.session_state.day_end)
    schedule_agent = ScheduleAgent(scheduler)

    if st.button("Generate schedule"):
        try:
            st.session_state.schedules = schedule_agent.build_resolved_plan(owner)
        except ValueError as exc:
            st.session_state.schedules = None
            st.error(str(exc))

    if not st.session_state.schedules:
        return
    
    schedules, resolution_logs = st.session_state.schedules
    remaining = scheduler.detect_conflicts(schedules)

    for resolution in resolution_logs:
        st.info(resolution)

    for warning in remaining:
        st.warning(warning)

    for schedule in schedules:
        pet_name = schedule.pet.name if schedule.pet else "Unknown pet"
        st.markdown(f"**{pet_name}** — {schedule.date}")
        if not schedule.entries:
            st.info(f"No tasks scheduled for {pet_name}.")
            continue
        render_calendar(schedule)
        if schedule.unscheduled_tasks:
            skipped = ", ".join(task.task_type for task in schedule.unscheduled_tasks)
            st.caption(f"Could not fit: {skipped}")


def render_homepage() -> None:
    """Landing page shown when no owner is selected yet."""
    st.title("🐾 PawPal+")
    st.caption("Your pet's day, planned for you.")
    st.info("Select or add an owner from the sidebar to see their dashboard.")


def render_dashboard(owner: Owner) -> None:
    """Dashboard for the active owner: their pets, tasks, and schedule."""
    st.title(f"🐾 {owner.first_name}'s Dashboard")

    render_owner_section(owner)
    st.divider()
    render_pet_section(owner)
    st.divider()
    render_task_section(owner)
    st.divider()
    render_schedule_section(owner)


def main() -> None:
    init_state()
    render_sidebar()

    owner = get_selected_owner()
    
    if owner is None:
        render_homepage()
    else:
        render_dashboard(owner)


main()
