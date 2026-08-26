from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.agents.chat_agent import router as agent_router, ChatAgent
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


def get_default_agent() -> ChatAgent:
    agent = agent_router.get_default()
    if not agent:
        raise HTTPException(status_code=400, detail="No agent available. Create one first.")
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