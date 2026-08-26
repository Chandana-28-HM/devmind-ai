import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from app.ai.brain import brain
from app.ai.providers import LLMMessage


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    DONE = "done"
    BLOCKED = "blocked"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskType(str, Enum):
    FEATURE = "feature"
    BUG = "bug"
    REFACTOR = "refactor"
    TEST = "test"
    DOCS = "docs"
    DEVOPS = "devops"
    RESEARCH = "research"


@dataclass
class SubTask:
    id: str
    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.TODO
    assignee: str | None = None
    estimated_hours: float | None = None
    actual_hours: float | None = None


@dataclass
class Task:
    id: str
    title: str
    description: str = ""
    type: TaskType = TaskType.FEATURE
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    assignee: str | None = None
    project_id: str | None = None
    epic_id: str | None = None
    parent_id: str | None = None
    subtasks: list[SubTask] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    estimated_hours: float | None = None
    actual_hours: float | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    due_date: datetime | None = None
    completed_at: datetime | None = None


@dataclass
class Epic:
    id: str
    title: str
    description: str = ""
    project_id: str | None = None
    tasks: list[Task] = field(default_factory=list)
    status: TaskStatus = TaskStatus.TODO
    created_at: datetime = field(default_factory=datetime.utcnow)
    target_date: datetime | None = None


@dataclass
class ProjectPlan:
    name: str
    description: str
    epics: list[Epic]
    tasks: list[Task]
    created_at: datetime = field(default_factory=datetime.utcnow)
    estimated_total_hours: float = 0


class ProjectManagerAgent:
    def __init__(self):
        self.projects: dict[str, ProjectPlan] = {}
        self.tasks: dict[str, Task] = {}
        self.epics: dict[str, Epic] = {}

    def create_project_plan(
        self,
        name: str,
        description: str,
        use_ai: bool = True,
    ) -> ProjectPlan:
        if use_ai:
            return self._create_plan_with_ai(name, description)
        else:
            return self._create_plan_template(name, description)

    def _create_plan_template(self, name: str, description: str) -> ProjectPlan:
        plan = ProjectPlan(name=name, description=description, epics=[], tasks=[])
        self.projects[name] = plan
        return plan

    async def _create_plan_with_ai(self, name: str, description: str) -> ProjectPlan:
        prompt = f"""Create a detailed project plan for:

Project: {name}
Description: {description}

Generate:
1. 3-5 Epics (major phases)
2. For each epic, 3-5 Tasks with:
   - Title
   - Description
   - Type (feature/bug/refactor/test/docs/devops/research)
   - Priority (low/medium/high/critical)
   - Estimated hours
   - Dependencies (other task IDs)
3. Subtasks for complex tasks (2-3 each)

Return JSON:
{{
  "epics": [
    {{
      "id": "epic-1",
      "title": "Authentication System",
      "description": "User auth with JWT",
      "tasks": [
        {{
          "id": "task-1",
          "title": "Setup auth library",
          "description": "Install and configure JWT library",
          "type": "feature",
          "priority": "high",
          "estimated_hours": 2,
          "dependencies": [],
          "subtasks": [
            {{"id": "sub-1", "title": "Install packages", "estimated_hours": 0.5}},
            {{"id": "sub-2", "title": "Configure middleware", "estimated_hours": 1.5}}
          ]
        }}
      ]
    }}
  ]
}}"""

        messages = [
            LLMMessage(role="system", content="You are a project manager. Create detailed, realistic project plans with proper task breakdown. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.4)
            data = json.loads(response.content)

            plan = ProjectPlan(name=name, description=description, epics=[], tasks=[])

            for epic_data in data.get("epics", []):
                epic = Epic(
                    id=epic_data.get("id", str(uuid.uuid4())),
                    title=epic_data["title"],
                    description=epic_data.get("description", ""),
                )
                self.epics[epic.id] = epic
                plan.epics.append(epic)

                for task_data in epic_data.get("tasks", []):
                    task = Task(
                        id=task_data.get("id", str(uuid.uuid4())),
                        title=task_data["title"],
                        description=task_data.get("description", ""),
                        type=TaskType(task_data.get("type", "feature")),
                        priority=TaskPriority(task_data.get("priority", "medium")),
                        estimated_hours=task_data.get("estimated_hours"),
                        epic_id=epic.id,
                        dependencies=task_data.get("dependencies", []),
                    )
                    for sub_data in task_data.get("subtasks", []):
                        task.subtasks.append(SubTask(
                            id=sub_data.get("id", str(uuid.uuid4())),
                            title=sub_data["title"],
                            estimated_hours=sub_data.get("estimated_hours"),
                        ))
                    self.tasks[task.id] = task
                    plan.tasks.append(task)
                    epic.tasks.append(task)
                    plan.estimated_total_hours += task.estimated_hours or 0

            self.projects[name] = plan
            return plan

        except Exception as e:
            return ProjectPlan(
                name=name,
                description=f"AI generation failed: {e}",
                epics=[],
                tasks=[],
            )

    def add_task(
        self,
        project_name: str,
        title: str,
        description: str = "",
        type: TaskType = TaskType.FEATURE,
        priority: TaskPriority = TaskPriority.MEDIUM,
        epic_id: str | None = None,
        estimated_hours: float | None = None,
    ) -> Task:
        task = Task(
            id=str(uuid.uuid4()),
            title=title,
            description=description,
            type=type,
            priority=priority,
            estimated_hours=estimated_hours,
            epic_id=epic_id,
            project_id=project_name,
        )
        self.tasks[task.id] = task

        if project_name in self.projects:
            self.projects[project_name].tasks.append(task)
            if estimated_hours:
                self.projects[project_name].estimated_total_hours += estimated_hours

        if epic_id and epic_id in self.epics:
            self.epics[epic_id].tasks.append(task)

        return task

    def update_task_status(self, task_id: str, status: TaskStatus) -> Task | None:
        task = self.tasks.get(task_id)
        if task:
            task.status = status
            task.updated_at = datetime.utcnow()
            if status == TaskStatus.DONE:
                task.completed_at = datetime.utcnow()
        return task

    def get_project_progress(self, project_name: str) -> dict[str, Any]:
        plan = self.projects.get(project_name)
        if not plan:
            return {"error": "Project not found"}

        total = len(plan.tasks)
        if total == 0:
            return {"progress": 0, "total_tasks": 0}

        done = sum(1 for t in plan.tasks if t.status == TaskStatus.DONE)
        in_progress = sum(1 for t in plan.tasks if t.status == TaskStatus.IN_PROGRESS)
        todo = sum(1 for t in plan.tasks if t.status == TaskStatus.TODO)
        blocked = sum(1 for t in plan.tasks if t.status == TaskStatus.BLOCKED)

        by_type = {}
        for t in plan.tasks:
            by_type[t.type.value] = by_type.get(t.type.value, 0) + 1

        by_priority = {}
        for t in plan.tasks:
            by_priority[t.priority.value] = by_priority.get(t.priority.value, 0) + 1

        return {
            "project": project_name,
            "progress": round((done / total) * 100, 1),
            "total_tasks": total,
            "completed": done,
            "in_progress": in_progress,
            "todo": todo,
            "blocked": blocked,
            "by_type": by_type,
            "by_priority": by_priority,
            "estimated_hours": plan.estimated_total_hours,
            "epics": [
                {
                    "id": e.id,
                    "title": e.title,
                    "tasks": len(e.tasks),
                    "completed": sum(1 for t in e.tasks if t.status == TaskStatus.DONE),
                }
                for e in plan.epics
            ],
        }

    def get_task_details(self, task_id: str) -> dict[str, Any] | None:
        task = self.tasks.get(task_id)
        if not task:
            return None

        return {
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "type": task.type.value,
            "status": task.status.value,
            "priority": task.priority.value,
            "estimated_hours": task.estimated_hours,
            "actual_hours": task.actual_hours,
            "dependencies": task.dependencies,
            "subtasks": [
                {
                    "id": s.id,
                    "title": s.title,
                    "status": s.status.value,
                    "estimated_hours": s.estimated_hours,
                }
                for s in task.subtasks
            ],
            "epic_id": task.epic_id,
            "created_at": task.created_at.isoformat(),
            "updated_at": task.updated_at.isoformat(),
        }

    def export_to_markdown(self, project_name: str) -> str:
        plan = self.projects.get(project_name)
        if not plan:
            return "Project not found"

        md = f"# {plan.name}\n\n{plan.description}\n\n"
        md += f"**Progress:** {self.get_project_progress(project_name)['progress']}%\n"
        md += f"**Estimated Hours:** {plan.estimated_total_hours}\n\n"

        for epic in plan.epics:
            md += f"## Epic: {epic.title}\n{epic.description}\n\n"
            for task in epic.tasks:
                status_emoji = {
                    TaskStatus.TODO: "⬜",
                    TaskStatus.IN_PROGRESS: "🔄",
                    TaskStatus.REVIEW: "👀",
                    TaskStatus.DONE: "✅",
                    TaskStatus.BLOCKED: "🚫",
                }.get(task.status, "⬜")
                
                priority_emoji = {
                    TaskPriority.LOW: "🟢",
                    TaskPriority.MEDIUM: "🟡",
                    TaskPriority.HIGH: "🟠",
                    TaskPriority.CRITICAL: "🔴",
                }.get(task.priority, "🟡")

                md += f"- {status_emoji} {priority_emoji} **{task.title}** ({task.type.value}) - {task.estimated_hours or 0}h\n"
                if task.description:
                    md += f"  {task.description}\n"
                if task.subtasks:
                    for sub in task.subtasks:
                        sub_emoji = "✅" if sub.status == TaskStatus.DONE else "⬜"
                        md += f"  - {sub_emoji} {sub.title}\n"
                md += "\n"

        return md