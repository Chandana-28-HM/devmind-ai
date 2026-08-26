from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.agents.chat_agent import router as agent_router, ChatAgent
from app.agents.debug_agent import DebugAgent, DebugResult
from app.agents.review_agent import CodeReviewAgent
from app.agents.test_agent import TestAgent, TestCase
from app.agents.sql_agent import SQLAgent, SQLResult
from app.agents.research_agent import ResearchAgent, ResearchResult
from app.agents.project_agent import ProjectManagerAgent, ProjectPlan, Task, TaskStatus, TaskPriority, TaskType
from app.agents.github_agent import GitHubAgent, PRReview, IssueTriage
from app.agents.devops_agent import DevOpsAgent, DevOpsOutput
from app.agents.security_agent import SecurityScanner, SecurityReport, Vulnerability, SASTFinding, SecretFinding
from app.agents.docs_agent import DocumentationGenerator, ProjectDocumentation
from app.agents.workflow_agent import WorkflowAgent, Workflow, WorkflowStep, WorkflowStatus, StepStatus, WorkflowTemplates
from app.ai.providers import LLMMessage


api_router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    provider: str | None = None
    model: str | None = None
    temperature: float = 0.7
    stream: bool = False


class ChatResponse(BaseModel):
    content: str
    model: str
    usage: dict | None = None


class ProjectRequest(BaseModel):
    path: str


class ProjectResponse(BaseModel):
    summary: str
    files: list[str]


class ProvidersResponse(BaseModel):
    providers: list[str]
    default: str | None


class DebugRequest(BaseModel):
    error: str
    stack_trace: str | None = None
    file_context: str | None = None
    use_ai: bool = True


class DebugResponse(BaseModel):
    likely_file: str | None
    problem: str
    suggested_fix: str
    confidence: int
    context_lines: list[str] | None = None


class ReviewRequest(BaseModel):
    file_path: str | None = None
    use_ai: bool = False


class TestRequest(BaseModel):
    file_path: str
    test_type: str = "unit"
    framework: str | None = None
    use_ai: bool = True


class TestRunRequest(BaseModel):
    test_path: str | None = None


class SQLRequest(BaseModel):
    question: str
    use_ai: bool = True


class SQLResponse(BaseModel):
    sql: str
    explanation: str
    columns: list[str]
    rows: list[dict]
    row_count: int
    execution_time_ms: float
    error: str | None = None


class ResearchRequest(BaseModel):
    query: str
    max_sources: int = 5
    depth: str = "standard"


class ResearchResponse(BaseModel):
    query: str
    summary: str
    sources: list[dict]
    key_points: list[str]
    recommendation: str | None = None
    timestamp: str


class CompareRequest(BaseModel):
    tech_a: str
    tech_b: str
    context: str = "general web development"


class ProjectPlanRequest(BaseModel):
    name: str
    description: str
    use_ai: bool = True


class TaskRequest(BaseModel):
    project_name: str
    title: str
    description: str = ""
    type: str = "feature"
    priority: str = "medium"
    epic_id: str | None = None
    estimated_hours: float | None = None


class TaskStatusRequest(BaseModel):
    task_id: str
    status: str


class PRAnalyzeRequest(BaseModel):
    repo: str
    pr_number: int


class IssueTriageRequest(BaseModel):
    repo: str
    issue_number: int


class GitHubTokenRequest(BaseModel):
    token: str


def get_default_agent() -> ChatAgent:
    agent = agent_router.get_default()
    if not agent:
        raise HTTPException(status_code=400, detail="No agent available. Create one first.")
    return agent


def get_debug_agent() -> DebugAgent:
    agent = agent_router.get_debug_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Debug agent not initialized. Load a project first.")
    return agent


def get_review_agent() -> CodeReviewAgent:
    agent = agent_router.get_review_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Review agent not initialized. Load a project first.")
    return agent


def get_test_agent() -> TestAgent:
    agent = agent_router.get_test_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Test agent not initialized. Load a project first.")
    return agent


def get_sql_agent() -> SQLAgent:
    agent = agent_router.get_sql_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="SQL agent not initialized.")
    return agent


def get_research_agent() -> ResearchAgent:
    agent = agent_router.get_research_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Research agent not initialized.")
    return agent


def get_project_agent() -> ProjectManagerAgent:
    agent = agent_router.get_project_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Project agent not initialized.")
    return agent


def get_github_agent() -> GitHubAgent:
    agent = agent_router.get_github_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="GitHub agent not initialized.")
    return agent


def get_devops_agent() -> DevOpsAgent:
    agent = agent_router.get_devops_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="DevOps agent not initialized.")
    return agent


def get_security_agent() -> SecurityScanner:
    agent = agent_router.get_security_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Security agent not initialized.")
    return agent


def get_docs_agent() -> DocumentationGenerator:
    agent = agent_router.get_docs_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Documentation agent not initialized.")
    return agent


def get_workflow_agent() -> WorkflowAgent:
    agent = agent_router.get_workflow_agent()
    if not agent:
        raise HTTPException(status_code=400, detail="Workflow agent not initialized.")
    return agent


@api_router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, agent: ChatAgent = Depends(get_default_agent)):
    try:
        response = await agent.chat(
            message=request.message,
            provider=request.provider,
            model=request.model,
            temperature=request.temperature,
            stream=request.stream,
        )
        if request.stream:
            return {"content": "", "model": "", "usage": None}
        return ChatResponse(
            content=response.content,
            model=response.model,
            usage=response.usage,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/chat/stream")
async def chat_stream(request: ChatRequest, agent: ChatAgent = Depends(get_default_agent)):
    from fastapi.responses import StreamingResponse

    async def generate():
        try:
            response = await agent.chat(
                message=request.message,
                provider=request.provider,
                model=request.model,
                temperature=request.temperature,
                stream=True,
            )
            async for chunk in response:
                yield f"data: {chunk}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: ERROR: {str(e)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@api_router.post("/project", response_model=ProjectResponse)
async def load_project(request: ProjectRequest, agent: ChatAgent = Depends(get_default_agent)):
    try:
        agent.set_project(request.path)
        files = await agent.async_scan_project()
        return ProjectResponse(
            summary=agent.get_project_summary(),
            files=list(files.keys()),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/project", response_model=ProjectResponse)
def get_project(agent: ChatAgent = Depends(get_default_agent)):
    if not agent.project_context:
        raise HTTPException(status_code=400, detail="No project loaded")
    return ProjectResponse(
        summary=agent.get_project_summary(),
        files=agent.project_context.get_file_list(),
    )


@api_router.post("/project/scan")
async def scan_project(agent: ChatAgent = Depends(get_default_agent)):
    if not agent.project_context:
        raise HTTPException(status_code=400, detail="No project loaded")
    files = await agent.async_scan_project()
    return {"files": list(files.keys()), "count": len(files)}


@api_router.get("/project/files/{file_path:path}")
def get_file(file_path: str, agent: ChatAgent = Depends(get_default_agent)):
    if not agent.project_context:
        raise HTTPException(status_code=400, detail="No project loaded")
    content = agent.project_context.get_file(file_path)
    if content is None:
        raise HTTPException(status_code=404, detail="File not found")
    return {"path": file_path, "content": content}


@api_router.post("/agent")
async def create_agent(request: ProjectRequest):
    import logging
    logging.info(f"Creating agent for path: {request.path}")
    agent = agent_router.create_agent("default", request.path)
    logging.info("Agent created, starting scan...")
    files = await agent.async_scan_project()
    logging.info(f"Scan complete: {len(files)} files")
    return {
        "name": "default",
        "summary": agent.get_project_summary(),
        "files": list(files.keys()),
    }


@api_router.get("/providers", response_model=ProvidersResponse)
def list_providers():
    from app.ai.brain import brain
    providers = brain.list_providers()
    default = next((p for p in providers if p == "default"), None)
    return ProvidersResponse(providers=providers, default=default)


@api_router.post("/chat/history/clear")
def clear_history(agent: ChatAgent = Depends(get_default_agent)):
    agent.clear_history()
    return {"message": "History cleared"}


@api_router.post("/debug", response_model=DebugResponse)
async def debug_error(request: DebugRequest, agent: DebugAgent = Depends(get_debug_agent)):
    try:
        if request.use_ai:
            result = await agent.analyze_with_ai(
                error_message=request.error,
                stack_trace=request.stack_trace,
                file_context=request.file_context,
            )
        else:
            result = agent.analyze_error(
                error_message=request.error,
                stack_trace=request.stack_trace,
                file_context=request.file_context,
            )
        return DebugResponse(
            likely_file=result.likely_file,
            problem=result.problem,
            suggested_fix=result.suggested_fix,
            confidence=result.confidence,
            context_lines=result.context_lines,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/debug/auto-fix")
async def debug_auto_fix(request: DebugRequest, agent: DebugAgent = Depends(get_debug_agent)):
    try:
        result = await agent.auto_fix(
            error_message=request.error,
            stack_trace=request.stack_trace,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/review")
async def review_code(request: ReviewRequest, agent: CodeReviewAgent = Depends(get_review_agent)):
    try:
        if request.file_path:
            if not agent.chat_agent or not agent.chat_agent.project_context:
                raise HTTPException(status_code=400, detail="No project loaded")
            content = agent.chat_agent.project_context.get_file(request.file_path)
            if not content:
                raise HTTPException(status_code=404, detail="File not found")
            if request.use_ai:
                issues = await agent.ai_review(request.file_path, content)
                return {"file": request.file_path, "issues": [
                    {"severity": i.severity, "category": i.category, "line": i.line,
                     "message": i.message, "suggestion": i.suggestion}
                    for i in issues
                ]}
            else:
                issues = agent.scan_file(request.file_path, content)
                return {"file": request.file_path, "issues": [
                    {"severity": i.severity, "category": i.category, "line": i.line,
                     "message": i.message, "suggestion": i.suggestion, "code": i.code_snippet}
                    for i in issues
                ]}
        else:
            return agent.review_project()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/test/generate")
async def generate_tests(request: TestRequest, agent: TestAgent = Depends(get_test_agent)):
    try:
        if request.use_ai:
            tests = await agent.ai_generate_tests(
                file_path=request.file_path,
                test_type=request.test_type,
                framework=request.framework,
            )
        else:
            tests = agent.generate_tests(
                file_path=request.file_path,
                test_type=request.test_type,
                framework=request.framework,
            )
        return {"tests": [
            {"name": t.name, "code": t.code, "type": t.type}
            for t in tests
        ]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/test/run")
def run_tests(request: TestRunRequest, agent: TestAgent = Depends(get_test_agent)):
    try:
        result = agent.run_tests(request.test_path)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/sql/query", response_model=SQLResponse)
async def sql_query(request: SQLRequest, agent: SQLAgent = Depends(get_sql_agent)):
    try:
        result = await agent.natural_language_to_sql(
            question=request.question,
            use_ai=request.use_ai,
        )
        return SQLResponse(
            sql=result.sql,
            explanation=result.explanation,
            columns=result.columns,
            rows=result.rows,
            row_count=result.row_count,
            execution_time_ms=result.execution_time_ms,
            error=result.error,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/sql/schema")
def get_sql_schema(agent: SQLAgent = Depends(get_sql_agent)):
    try:
        schema = agent.get_schema()
        return {"tables": {
            name: {
                "columns": info.columns,
                "primary_keys": info.primary_keys,
                "foreign_keys": info.foreign_keys,
                "indexes": info.indexes,
                "row_count": info.row_count,
            }
            for name, info in schema.items()
        }}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/sql/schema/summary")
def get_sql_schema_summary(agent: SQLAgent = Depends(get_sql_agent)):
    try:
        return {"summary": agent.get_schema_summary()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/sql/explain")
async def explain_sql(request: SQLRequest, agent: SQLAgent = Depends(get_sql_agent)):
    try:
        explanation = await agent.explain_sql(request.question)
        return {"explanation": explanation}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/research", response_model=ResearchResponse)
async def research(request: ResearchRequest, agent: ResearchAgent = Depends(get_research_agent)):
    try:
        result = await agent.research(
            query=request.query,
            max_sources=request.max_sources,
            depth=request.depth,
        )
        return ResearchResponse(
            query=result.query,
            summary=result.summary,
            sources=[
                {"title": s.title, "url": s.url, "snippet": s.snippet, "source": s.source}
                for s in result.sources
            ],
            key_points=result.key_points,
            recommendation=result.recommendation,
            timestamp=result.timestamp,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/research/compare")
async def compare_technologies(request: CompareRequest, agent: ResearchAgent = Depends(get_research_agent)):
    try:
        result = await agent.compare_technologies(
            tech_a=request.tech_a,
            tech_b=request.tech_b,
            context=request.context,
        )
        return ResearchResponse(
            query=result.query,
            summary=result.summary,
            sources=[
                {"title": s.title, "url": s.url, "snippet": s.snippet, "source": s.source}
                for s in result.sources
            ],
            key_points=result.key_points,
            recommendation=result.recommendation,
            timestamp=result.timestamp,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/project/plan")
async def create_project_plan(request: ProjectPlanRequest, agent: ProjectManagerAgent = Depends(get_project_agent)):
    try:
        plan = agent.create_project_plan(
            name=request.name,
            description=request.description,
            use_ai=request.use_ai,
        )
        return {
            "name": plan.name,
            "description": plan.description,
            "estimated_total_hours": plan.estimated_total_hours,
            "epics": [
                {
                    "id": e.id,
                    "title": e.title,
                    "description": e.description,
                    "tasks": [
                        {
                            "id": t.id,
                            "title": t.title,
                            "type": t.type.value,
                            "priority": t.priority.value,
                            "estimated_hours": t.estimated_hours,
                            "subtasks": [
                                {"id": s.id, "title": s.title, "estimated_hours": s.estimated_hours}
                                for s in t.subtasks
                            ],
                        }
                        for t in e.tasks
                    ],
                }
                for e in plan.epics
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/project/task")
def add_task(request: TaskRequest, agent: ProjectManagerAgent = Depends(get_project_agent)):
    try:
        task = agent.add_task(
            project_name=request.project_name,
            title=request.title,
            description=request.description,
            type=TaskType(request.type),
            priority=TaskPriority(request.priority),
            epic_id=request.epic_id,
            estimated_hours=request.estimated_hours,
        )
        return {
            "id": task.id,
            "title": task.title,
            "type": task.type.value,
            "priority": task.priority.value,
            "estimated_hours": task.estimated_hours,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/project/task/status")
def update_task_status(request: TaskStatusRequest, agent: ProjectManagerAgent = Depends(get_project_agent)):
    try:
        task = agent.update_task_status(request.task_id, TaskStatus(request.status))
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        return {"id": task.id, "status": task.status.value}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/project/{project_name}/progress")
def get_project_progress(project_name: str, agent: ProjectManagerAgent = Depends(get_project_agent)):
    try:
        return agent.get_project_progress(project_name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/project/{project_name}/export")
def export_project_markdown(project_name: str, agent: ProjectManagerAgent = Depends(get_project_agent)):
    try:
        markdown = agent.export_to_markdown(project_name)
        return {"markdown": markdown}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/github/token")
def set_github_token(request: GitHubTokenRequest, agent: GitHubAgent = Depends(get_github_agent)):
    agent.set_token(request.token)
    return {"message": "GitHub token set"}


@api_router.post("/github/pr/analyze")
async def analyze_pr(request: PRAnalyzeRequest, agent: GitHubAgent = Depends(get_github_agent)):
    try:
        result = await agent.analyze_pr(request.repo, request.pr_number)
        return {
            "pr_number": result.pr_number,
            "repo": result.repo,
            "summary": result.summary,
            "issues": result.issues,
            "suggestions": result.suggestions,
            "risk_level": result.risk_level,
            "files_reviewed": result.files_reviewed,
            "lines_changed": result.lines_changed,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/github/issue/triage")
async def triage_issue(request: IssueTriageRequest, agent: GitHubAgent = Depends(get_github_agent)):
    try:
        result = await agent.triage_issue(request.repo, request.issue_number)
        return {
            "issue_number": result.issue_number,
            "repo": result.repo,
            "title": result.title,
            "labels": result.labels,
            "priority": result.priority,
            "category": result.category,
            "suggested_assignee": result.suggested_assignee,
            "estimated_effort": result.estimated_effort,
            "similar_issues": result.similar_issues,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/github/pr/description")
async def generate_pr_description(request: PRAnalyzeRequest, agent: GitHubAgent = Depends(get_github_agent)):
    try:
        description = await agent.generate_pr_description(request.repo, request.pr_number)
        return {"description": description}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# DevOps Agent Endpoints
class DevOpsGenerateRequest(BaseModel):
    use_ai: bool = True

@api_router.post("/devops/generate")
async def generate_devops(request: DevOpsGenerateRequest, agent: DevOpsAgent = Depends(get_devops_agent)):
    try:
        output = await agent.generate_devops(use_ai=request.use_ai)
        return {
            "dockerfile": output.dockerfile,
            "docker_compose": output.docker_compose,
            "github_actions": output.github_actions,
            "gitlab_ci": output.gitlab_ci,
            "env_template": output.env_template,
            "kubernetes": output.kubernetes,
            "readme": output.readme,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/devops/save")
async def save_devops(request: DevOpsGenerateRequest, agent: DevOpsAgent = Depends(get_devops_agent)):
    try:
        files = agent.save_outputs()
        return {"files": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/devops/analyze")
def analyze_devops(agent: DevOpsAgent = Depends(get_devops_agent)):
    try:
        analysis = agent.analyze_project()
        return {
            "project_type": analysis.project_type,
            "framework": analysis.framework,
            "port": analysis.port,
            "database": analysis.database,
            "build_tool": analysis.build_tool,
            "dependencies": analysis.dependencies,
            "services": analysis.services,
            "env_vars": analysis.env_vars,
            "has_dockerfile": analysis.has_dockerfile,
            "has_docker_compose": analysis.has_docker_compose,
            "has_ci_cd": analysis.has_ci_cd,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Security Agent Endpoints
@api_router.post("/security/scan")
def security_scan(agent: SecurityScanner = Depends(get_security_agent)):
    try:
        report = agent.generate_report()
        return {
            "summary": report.summary,
            "vulnerabilities": [
                {
                    "id": v.id,
                    "title": v.title,
                    "severity": v.severity,
                    "package": v.package,
                    "version": v.version,
                    "fixed_version": v.fixed_version,
                    "description": v.description,
                    "cve": v.cve,
                }
                for v in report.vulnerabilities
            ],
            "sast_findings": [
                {
                    "file": f.file,
                    "line": f.line,
                    "rule_id": f.rule_id,
                    "severity": f.severity,
                    "message": f.message,
                    "code": f.code,
                    "category": f.category,
                }
                for f in report.sast_findings
            ],
            "secrets": [
                {
                    "file": s.file,
                    "line": s.line,
                    "type": s.type,
                    "value": s.value,
                    "entropy": s.entropy,
                }
                for s in report.secrets
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/security/dependencies")
def scan_dependencies(agent: SecurityScanner = Depends(get_security_agent)):
    try:
        vulns = agent.scan_dependencies()
        return {"vulnerabilities": [
            {"id": v.id, "title": v.title, "severity": v.severity, "package": v.package, "version": v.version, "fixed_version": v.fixed_version, "description": v.description, "cve": v.cve}
            for v in vulns
        ]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/security/sast")
def scan_sast(agent: SecurityScanner = Depends(get_security_agent)):
    try:
        findings = agent.scan_sast()
        return {"findings": [
            {"file": f.file, "line": f.line, "rule_id": f.rule_id, "severity": f.severity, "message": f.message, "code": f.code, "category": f.category}
            for f in findings
        ]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/security/secrets")
def scan_secrets(agent: SecurityScanner = Depends(get_security_agent)):
    try:
        secrets = agent.scan_secrets()
        return {"secrets": [
            {"file": s.file, "line": s.line, "type": s.type, "value": s.value, "entropy": s.entropy}
            for s in secrets
        ]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/security/ai-review")
async def ai_security_review(request: ReviewRequest, agent: SecurityScanner = Depends(get_security_agent)):
    try:
        if not request.file_path:
            raise HTTPException(status_code=400, detail="File path required")
        
        if not agent.chat_agent or not agent.chat_agent.project_context:
            raise HTTPException(status_code=400, detail="No project loaded")
        
        content = agent.chat_agent.project_context.get_file(request.file_path)
        if not content:
            raise HTTPException(status_code=404, detail="File not found")
        
        findings = await agent.ai_security_review(request.file_path, content)
        return {"findings": [
            {"file": f.file, "line": f.line, "rule_id": f.rule_id, "severity": f.severity, "message": f.message, "code": f.code, "category": f.category}
            for f in findings
        ]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Documentation Agent Endpoints
class DocsGenerateRequest(BaseModel):
    format: str = "markdown"
    enhance: bool = False

@api_router.post("/docs/generate")
async def generate_docs(request: DocsGenerateRequest, agent: DocumentationGenerator = Depends(get_docs_agent)):
    try:
        docs = agent._analyze_project()
        if request.enhance:
            docs = await agent.ai_enhance_docs(docs)
        content = agent.generate(request.format)
        return {"content": content, "format": request.format}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/docs/save")
async def save_docs(request: DocsGenerateRequest, agent: DocumentationGenerator = Depends(get_docs_agent)):
    try:
        files = agent.save(format=request.format)
        return {"files": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/docs/analyze")
def analyze_docs(agent: DocumentationGenerator = Depends(get_docs_agent)):
    try:
        docs = agent._analyze_project()
        return {
            "modules": docs.modules,
            "api_endpoints": len(docs.api_docs),
            "code_items": len(docs.code_docs),
            "dependencies": list(docs.dependencies.keys()),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Workflow Agent Endpoints
class WorkflowCreateRequest(BaseModel):
    name: str
    description: str
    steps: list[dict]

class WorkflowExecuteRequest(BaseModel):
    workflow_id: str

@api_router.post("/workflow/create")
def create_workflow(request: WorkflowCreateRequest, agent: WorkflowAgent = Depends(get_workflow_agent)):
    try:
        workflow = agent.create_workflow(request.name, request.description, request.steps)
        return {"id": workflow.id, "name": workflow.name, "description": workflow.description, "steps": len(workflow.steps)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/workflow/execute")
async def execute_workflow(request: WorkflowExecuteRequest, agent: WorkflowAgent = Depends(get_workflow_agent)):
    try:
        workflow = await agent.execute_workflow(request.workflow_id)
        return {
            "id": workflow.id,
            "status": workflow.status.value,
            "started_at": workflow.started_at.isoformat() if workflow.started_at else None,
            "completed_at": workflow.completed_at.isoformat() if workflow.completed_at else None,
            "steps": [
                {
                    "id": s.id,
                    "name": s.name,
                    "status": s.status.value,
                    "result": s.result,
                    "error": s.error,
                }
                for s in workflow.steps
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/workflow/{workflow_id}")
def get_workflow(workflow_id: str, agent: WorkflowAgent = Depends(get_workflow_agent)):
    try:
        workflow = agent.get_workflow(workflow_id)
        if not workflow:
            raise HTTPException(status_code=404, detail="Workflow not found")
        return {
            "id": workflow.id,
            "name": workflow.name,
            "description": workflow.description,
            "status": workflow.status.value,
            "steps": [
                {
                    "id": s.id,
                    "name": s.name,
                    "agent": s.agent,
                    "action": s.action,
                    "status": s.status.value,
                    "result": s.result,
                    "error": s.error,
                }
                for s in workflow.steps
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/workflow/templates")
def list_workflow_templates():
    return {
        "code_review_pipeline": WorkflowTemplates.code_review_pipeline(),
        "feature_development": WorkflowTemplates.feature_development(),
        "bug_fix_workflow": WorkflowTemplates.bug_fix_workflow(),
        "project_setup_workflow": WorkflowTemplates.project_setup_workflow(),
        "database_migration_workflow": WorkflowTemplates.database_migration_workflow(),
        "refactoring_workflow": WorkflowTemplates.refactoring_workflow(),
    }


@api_router.post("/workflow/template/{template_name}")
def create_from_template(template_name: str, agent: WorkflowAgent = Depends(get_workflow_agent)):
    try:
        templates = {
            "code_review_pipeline": WorkflowTemplates.code_review_pipeline,
            "feature_development": WorkflowTemplates.feature_development,
            "bug_fix_workflow": WorkflowTemplates.bug_fix_workflow,
            "project_setup_workflow": WorkflowTemplates.project_setup_workflow,
            "database_migration_workflow": WorkflowTemplates.database_migration_workflow,
            "refactoring_workflow": WorkflowTemplates.refactoring_workflow,
        }
        if template_name not in templates:
            raise HTTPException(status_code=404, detail="Template not found")
        template = templates[template_name]()
        workflow = agent.create_workflow(template["name"], template["description"], template["steps"])
        return {"id": workflow.id, "name": workflow.name, "steps": len(workflow.steps)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))