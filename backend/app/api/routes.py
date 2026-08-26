from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.agents.chat_agent import router as agent_router, ChatAgent
from app.agents.debug_agent import DebugAgent, DebugResult
from app.agents.review_agent import CodeReviewAgent
from app.agents.test_agent import TestAgent, TestCase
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
def load_project(request: ProjectRequest, agent: ChatAgent = Depends(get_default_agent)):
    try:
        agent.set_project(request.path)
        files = agent.scan_project()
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
def scan_project(agent: ChatAgent = Depends(get_default_agent)):
    if not agent.project_context:
        raise HTTPException(status_code=400, detail="No project loaded")
    files = agent.scan_project()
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
def create_agent(request: ProjectRequest):
    agent = agent_router.create_agent("default", request.path)
    files = agent.scan_project()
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