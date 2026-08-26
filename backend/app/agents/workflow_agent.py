import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable

from app.ai.brain import brain
from app.ai.providers import LLMMessage


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"


@dataclass
class WorkflowStep:
    id: str
    name: str
    agent: str  # chat, debug, review, test, sql, research, project, github, devops, security, docs
    action: str  # method to call on the agent
    params: dict[str, Any]
    depends_on: list[str] = field(default_factory=list)
    condition: str | None = None  # Python expression to evaluate
    retry_count: int = 0
    max_retries: int = 3
    timeout_seconds: int = 300
    status: StepStatus = StepStatus.PENDING
    result: Any = None
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


@dataclass
class Workflow:
    id: str
    name: str
    description: str
    steps: list[WorkflowStep]
    status: WorkflowStatus = WorkflowStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    context: dict[str, Any] = field(default_factory=dict)


class WorkflowAgent:
    def __init__(self):
        self.workflows: dict[str, Workflow] = {}
        self.agent_registry: dict[str, Any] = {}

    def register_agent(self, name: str, agent: Any):
        self.agent_registry[name] = agent

    def create_workflow(
        self,
        name: str,
        description: str,
        steps: list[dict[str, Any]],
    ) -> Workflow:
        workflow_steps = []
        for step_data in steps:
            step = WorkflowStep(
                id=step_data.get("id", str(uuid.uuid4())),
                name=step_data["name"],
                agent=step_data["agent"],
                action=step_data["action"],
                params=step_data.get("params", {}),
                depends_on=step_data.get("depends_on", []),
                condition=step_data.get("condition"),
                max_retries=step_data.get("max_retries", 3),
                timeout_seconds=step_data.get("timeout_seconds", 300),
            )
            workflow_steps.append(step)

        workflow = Workflow(
            id=str(uuid.uuid4()),
            name=name,
            description=description,
            steps=workflow_steps,
        )
        self.workflows[workflow.id] = workflow
        return workflow

    async def execute_workflow(self, workflow_id: str) -> Workflow:
        workflow = self.workflows.get(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")

        workflow.status = WorkflowStatus.RUNNING
        workflow.started_at = datetime.utcnow()

        completed_steps = set()
        step_map = {s.id: s for s in workflow.steps}

        while True:
            # Find runnable steps
            runnable = []
            for step in workflow.steps:
                if step.status != StepStatus.PENDING:
                    continue
                
                # Check dependencies
                deps_met = all(dep_id in completed_steps for dep_id in step.depends_on)
                if not deps_met:
                    continue
                
                # Check condition
                if step.condition:
                    try:
                        if not eval(step.condition, {"context": workflow.context, "steps": {s.id: s.result for s in workflow.steps}}):
                            step.status = StepStatus.SKIPPED
                            completed_steps.add(step.id)
                            continue
                    except Exception:
                        step.status = StepStatus.SKIPPED
                        completed_steps.add(step.id)
                        continue
                
                runnable.append(step)

            if not runnable:
                # Check if all done
                all_done = all(s.status in {StepStatus.COMPLETED, StepStatus.SKIPPED, StepStatus.FAILED} for s in workflow.steps)
                if all_done:
                    break
                # Wait a bit for running steps
                await asyncio.sleep(0.1)
                continue

            # Execute runnable steps in parallel
            tasks = [self._execute_step(workflow, step) for step in runnable]
            await asyncio.gather(*tasks)

            # Update completed
            for step in runnable:
                if step.status == StepStatus.COMPLETED:
                    completed_steps.add(step.id)
                    workflow.context[f"step_{step.id}"] = step.result

        # Determine final status
        if all(s.status == StepStatus.COMPLETED or s.status == StepStatus.SKIPPED for s in workflow.steps):
            workflow.status = WorkflowStatus.COMPLETED
        else:
            workflow.status = WorkflowStatus.FAILED

        workflow.completed_at = datetime.utcnow()
        return workflow

    async def _execute_step(self, workflow: Workflow, step: WorkflowStep):
        step.status = StepStatus.RUNNING
        step.started_at = datetime.utcnow()

        agent = self.agent_registry.get(step.agent)
        if not agent:
            step.status = StepStatus.FAILED
            step.error = f"Agent '{step.agent}' not registered"
            step.completed_at = datetime.utcnow()
            return

        method = getattr(agent, step.action, None)
        if not method:
            step.status = StepStatus.FAILED
            step.error = f"Action '{step.action}' not found on agent '{step.agent}'"
            step.completed_at = datetime.utcnow()
            return

        # Resolve params with context
        resolved_params = self._resolve_params(step.params, workflow.context)

        for attempt in range(step.max_retries + 1):
            try:
                if asyncio.iscoroutinefunction(method):
                    step.result = await asyncio.wait_for(
                        method(**resolved_params),
                        timeout=step.timeout_seconds,
                    )
                else:
                    step.result = await asyncio.wait_for(
                        asyncio.to_thread(method, **resolved_params),
                        timeout=step.timeout_seconds,
                    )
                step.status = StepStatus.COMPLETED
                step.completed_at = datetime.utcnow()
                return
            except asyncio.TimeoutError:
                step.error = f"Step timed out after {step.timeout_seconds}s"
            except Exception as e:
                step.error = str(e)
            
            if attempt < step.max_retries:
                step.retry_count = attempt + 1
                await asyncio.sleep(2 ** attempt)  # Exponential backoff

        step.status = StepStatus.FAILED
        step.completed_at = datetime.utcnow()

    def _resolve_params(self, params: dict, context: dict) -> dict:
        resolved = {}
        for key, value in params.items():
            if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
                # Template variable
                expr = value[2:-2].strip()
                try:
                    resolved[key] = eval(expr, {"context": context})
                except Exception:
                    resolved[key] = value
            elif isinstance(value, dict):
                resolved[key] = self._resolve_params(value, context)
            elif isinstance(value, list):
                resolved[key] = [
                    self._resolve_params(item, context) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                resolved[key] = value
        return resolved

    def get_workflow(self, workflow_id: str) -> Workflow | None:
        return self.workflows.get(workflow_id)

    def list_workflows(self) -> list[Workflow]:
        return list(self.workflows.values())

    def cancel_workflow(self, workflow_id: str) -> bool:
        workflow = self.workflows.get(workflow_id)
        if workflow and workflow.status == WorkflowStatus.RUNNING:
            workflow.status = WorkflowStatus.FAILED
            workflow.completed_at = datetime.utcnow()
            return True
        return False


# Pre-built workflow templates
class WorkflowTemplates:
    @staticmethod
    def code_review_pipeline() -> dict:
        return {
            "name": "Code Review Pipeline",
            "description": "Complete code review: security scan, static analysis, test generation",
            "steps": [
                {"id": "scan", "name": "Security Scan", "agent": "security", "action": "generate_report", "params": {}},
                {"id": "review", "name": "Code Review", "agent": "review", "action": "review_project", "params": {}},
                {"id": "tests", "name": "Generate Tests", "agent": "test", "action": "generate_tests", "params": {"file_path": "{{context.step_scan.get('high_risk_files', ['main.py'])[0]}}", "use_ai": True}},
            ]
        }

    @staticmethod
    def feature_development() -> dict:
        return {
            "name": "Feature Development",
            "description": "Plan, implement, test, and document a new feature",
            "steps": [
                {"id": "plan", "name": "Create Plan", "agent": "project", "action": "create_project_plan", "params": {"name": "New Feature", "description": "Implement user authentication with JWT", "use_ai": True}},
                {"id": "research", "name": "Research Best Practices", "agent": "research", "action": "find_best_practices", "params": {"topic": "JWT authentication", "language": "python"}, "depends_on": ["plan"]},
                {"id": "implement", "name": "Generate Implementation", "agent": "chat", "action": "chat", "params": {"message": "Generate JWT authentication code for FastAPI", "provider": "default"}, "depends_on": ["research"]},
                {"id": "test", "name": "Generate Tests", "agent": "test", "action": "generate_tests", "params": {"file_path": "auth.py", "use_ai": True}, "depends_on": ["implement"]},
                {"id": "review", "name": "Security Review", "agent": "security", "action": "scan_sast", "params": {}, "depends_on": ["implement"]},
                {"id": "docs", "name": "Generate Documentation", "agent": "docs", "action": "generate", "params": {}, "depends_on": ["test", "review"]},
            ]
        }

    @staticmethod
    def bug_fix_workflow() -> dict:
        return {
            "name": "Bug Fix Workflow",
            "description": "Analyze bug, create fix, test, and verify",
            "steps": [
                {"id": "debug", "name": "Analyze Bug", "agent": "debug", "action": "analyze_with_ai", "params": {"error_message": "{{context.bug_report.error}}", "stack_trace": "{{context.bug_report.stack_trace}}", "use_ai": True}},
                {"id": "fix", "name": "Generate Fix", "agent": "debug", "action": "auto_fix", "params": {"error_message": "{{context.bug_report.error}}", "stack_trace": "{{context.bug_report.stack_trace}}"}, "depends_on": ["debug"]},
                {"id": "test", "name": "Generate Regression Tests", "agent": "test", "action": "generate_tests", "params": {"file_path": "{{context.step_debug.likely_file}}", "test_type": "edge", "use_ai": True}, "depends_on": ["fix"]},
                {"id": "run_tests", "name": "Run Tests", "agent": "test", "action": "run_tests", "params": {"test_path": "tests/"}, "depends_on": ["test"]},
                {"id": "review", "name": "Review Fix", "agent": "review", "action": "scan_file", "params": {"file_path": "{{context.step_debug.likely_file}}"}, "depends_on": ["fix"]},
            ]
        }

    @staticmethod
    def project_setup_workflow() -> dict:
        return {
            "name": "Project Setup",
            "description": "Initialize new project with DevOps, security, and documentation",
            "steps": [
                {"id": "devops", "name": "Generate DevOps", "agent": "devops", "action": "generate_devops", "params": {"use_ai": True}},
                {"id": "security", "name": "Security Baseline", "agent": "security", "action": "generate_report", "params": {}},
                {"id": "docs", "name": "Generate Documentation", "agent": "docs", "action": "generate", "params": {}},
                {"id": "project_plan", "name": "Create Project Plan", "agent": "project", "action": "create_project_plan", "params": {"name": "New Project", "description": "Initialize project structure", "use_ai": True}},
            ]
        }

    @staticmethod
    def database_migration_workflow() -> dict:
        return {
            "name": "Database Migration",
            "description": "Plan and execute database migration safely",
            "steps": [
                {"id": "analyze", "name": "Analyze Schema", "agent": "sql", "action": "get_schema", "params": {"refresh": True}},
                {"id": "plan", "name": "Plan Migration", "agent": "chat", "action": "chat", "params": {"message": "Create migration plan for schema changes", "provider": "default"}, "depends_on": ["analyze"]},
                {"id": "devops", "name": "Update DevOps", "agent": "devops", "action": "generate_devops", "params": {"use_ai": True}, "depends_on": ["plan"]},
                {"id": "tests", "name": "Generate Migration Tests", "agent": "test", "action": "generate_tests", "params": {"file_path": "migrations/", "test_type": "integration", "use_ai": True}, "depends_on": ["plan"]},
            ]
        }

    @staticmethod
    def refactoring_workflow() -> dict:
        return {
            "name": "Refactoring Pipeline",
            "description": "Safe refactoring with analysis, tests, and verification",
            "steps": [
                {"id": "analyze", "name": "Analyze Code", "agent": "review", "action": "review_project", "params": {}},
                {"id": "tests", "name": "Generate Test Coverage", "agent": "test", "action": "generate_tests", "params": {"file_path": "{{context.high_priority_files[0]}}", "test_type": "unit", "use_ai": True}, "depends_on": ["analyze"]},
                {"id": "run_tests", "name": "Run Existing Tests", "agent": "test", "action": "run_tests", "params": {}, "depends_on": ["tests"]},
                {"id": "refactor", "name": "Generate Refactored Code", "agent": "chat", "action": "chat", "params": {"message": "Refactor the code following best practices", "provider": "default"}, "depends_on": ["run_tests"]},
                {"id": "verify", "name": "Verify Refactor", "agent": "test", "action": "run_tests", "params": {}, "depends_on": ["refactor"]},
                {"id": "security", "name": "Security Check", "agent": "security", "action": "scan_sast", "params": {}, "depends_on": ["refactor"]},
            ]
        }