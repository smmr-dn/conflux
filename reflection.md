# PawPal+ Project Reflection

## 1. System Design

**a. Initial design**

My initial UML design consists of the core entities which are Owner, Pet, Task, and Schedule. For Owner, each owner can be assigned to multiple Pets but each Pet can only be referenced to one Owner. The Pet class holds different properties that represent the Pet such as name, breed, type (dog or cat), weight, and color. The owner can add or edit pets. Also, they can retrieve the information of their own pets. Each Pet has mulitple Tasks, each of which is specified task type (such as walks, feeding, meds, enrichment, grooming, etc.), level of priority, contraints, and duration. Each task is editable and reassigned to different pets if needed. The Schedule class holds the Pet as one of its primary property since each pet has its own schedule. Multiple tasks are stored within one schedule.

**b. Design changes**

Claude gave me some helpful suggestions by adding two more entities (DailyScheduler and SchedulEntry) for my existing methods and their return type such as passing task into Owner.add_task(pet_id, task) or updated_pet into Owner.edit_pet(pet_id, updated_pet). It also extended Task to support real scheduling constraints: earliest_start, latest_end, is_recurring, and recurrence_rule. For relationship, Claude suggested adding more explicit relationships that are Scheduler uses Task, creates DailySchedule, DailySchedule contains ScheduleEntry, and ScheduleEntry references Task.

---

## 2. Scheduling Logic and Tradeoffs

**a. Constraints and priorities**

My scheduler considers priority and preferred start time as the factors that matter most when generating schedules. The preferred start time is also the deciding factor that helps my Scheduler detect task conflicts.

**b. Tradeoffs**

- Describe one tradeoff your scheduler makes.
- Why is that tradeoff reasonable for this scenario?

---

## 3. AI Collaboration

**a. How you used AI**

- How did you use AI tools during this project (for example: design brainstorming, debugging, refactoring)?
- What kinds of prompts or questions were most helpful?

**b. Judgment and verification**

- Describe one moment where you did not accept an AI suggestion as-is.
- How did you evaluate or verify what the AI suggested?

---

## 4. Testing and Verification

**a. What you tested**

- What behaviors did you test?
- Why were these tests important?

**b. Confidence**

- How confident are you that your scheduler works correctly?
- What edge cases would you test next if you had more time?

---

## 5. Reflection

**a. What went well**

- What part of this project are you most satisfied with?

**b. What you would improve**

- If you had another iteration, what would you improve or redesign?

**c. Key takeaway**

- What is one important thing you learned about designing systems or working with AI on this project?
