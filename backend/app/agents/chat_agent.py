import os
import asyncio
from pathlib import Path
from typing import Any, TYPE_CHECKING

from app.ai.brain import brain
from app.ai.providers import LLMMessage

if TYPE_CHECKING:
    from app.agents.debug_agent import DebugAgent
    from app.agents.review_agent import CodeReviewAgent
    from app.agents.test_agent import TestAgent
    from app.agents.sql_agent import SQLAgent
    from app.agents.research_agent import ResearchAgent
    from app.agents.project_agent import ProjectManagerAgent
    from app.agents.github_agent import GitHubAgent
    from app.agents.devops_agent import DevOpsAgent
    from app.agents.security_agent import SecurityScanner
    from app.agents.docs_agent import DocumentationGenerator
    from app.agents.workflow_agent import WorkflowAgent


class ProjectContext:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        self._file_index: dict[str, str] = {}
        self._indexed = False

    def scan(self, max_files: int = 100, max_size: int = 50000) -> dict[str, str]:
        if self._indexed:
            return self._file_index

        extensions = {
            ".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml",
            ".md", ".txt", ".toml", ".ini", ".cfg", ".env", ".sql",
            ".html", ".css", ".scss", ".vue", ".svelte", ".rs", ".go",
            ".java", ".kt", ".rb", ".php", ".cs", ".cpp", ".c", ".h",
        }

        ignore_dirs = {
            "__pycache__", ".git", "node_modules", ".venv", "venv", "env",
            "dist", "build", ".next", ".turbo", "target", ".idea", ".vscode",
        }

        count = 0
        for file_path in self.project_path.rglob("*"):
            if count >= max_files:
                break

            if not file_path.is_file():
                continue

            if any(part in ignore_dirs for part in file_path.parts):
                continue

            if file_path.suffix not in extensions:
                continue

            try:
                if file_path.stat().st_size > max_size:
                    continue

                content = file_path.read_text(encoding="utf-8", errors="ignore")
                rel_path = file_path.relative_to(self.project_path).as_posix()
                self._file_index[rel_path] = content
                count += 1
            except Exception:
                continue

        self._indexed = True
        return self._file_index

    async def async_scan(self, max_files: int = 100, max_size: int = 50000) -> dict[str, str]:
        import logging
        logging.info("async_scan starting")
        result = await asyncio.to_thread(self.scan, max_files, max_size)
        logging.info(f"async_scan completed: {len(result)} files")
        return result

    def get_file(self, path: str) -> str | None:
        return self._file_index.get(path)

    def get_file_list(self) -> list[str]:
        return list(self._file_index.keys())

    def get_context_summary(self) -> str:
        if not self._file_index:
            return "No files indexed."

        files = self.get_file_list()
        summary = f"Project: {self.project_path.name}\n"
        summary += f"Files indexed: {len(files)}\n\n"
        summary += "File structure:\n"
        for f in sorted(files):
            summary += f"  {f}\n"
        return summary


class ChatAgent:
    def __init__(self, project_path: str | None = None):
        self.project_context = ProjectContext(project_path) if project_path else None
        self.conversation_history: list[LLMMessage] = []
        self._system_prompt = self._get_system_prompt()

    def _get_system_prompt(self) -> str:
        base_prompt = """You are DevMind AI, an AI Software Engineering Agent.
You help developers understand, write, debug, and maintain code.

Your capabilities:
- Explain code and architecture
- Generate and modify code
- Find bugs and suggest fixes
- Refactor and optimize code
- Write tests
- Research technical topics
- Plan projects and tasks

When working with a project:
1. First understand the project structure and relevant files
2. Provide accurate, actionable answers
3. Reference specific files and line numbers when possible
4. Be concise but thorough"""
        
        if self.project_context:
            base_prompt += f"\n\nCurrent project context:\n{self.project_context.get_context_summary()}"
        
        return base_prompt

    def set_project(self, project_path: str) -> None:
        self.project_context = ProjectContext(project_path)
        self._system_prompt = self._get_system_prompt()

    def scan_project(self) -> dict[str, str]:
        if not self.project_context:
            raise ValueError("No project set")
        return self.project_context.scan()

    async def async_scan_project(self) -> dict[str, str]:
        import logging
        logging.info("async_scan_project called")
        if not self.project_context:
            raise ValueError("No project set")
        result = await self.project_context.async_scan()
        logging.info(f"async_scan_project completed: {len(result)} files")
        return result

    def get_project_summary(self) -> str:
        if not self.project_context:
            return "No project loaded"
        return self.project_context.get_context_summary()

    async def chat(
        self,
        message: str,
        provider: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        stream: bool = False,
    ) -> Any:
        self.conversation_history.append(LLMMessage(role="user", content=message))

        messages = [LLMMessage(role="system", content=self._system_prompt)]
        messages.extend(self.conversation_history[-20:])

        response = await brain.chat(
            messages=messages,
            provider=provider,
            model=model,
            temperature=temperature,
            stream=stream,
        )

        if not stream:
            self.conversation_history.append(
                LLMMessage(role="assistant", content=response.content)
            )

        return response

    def clear_history(self) -> None:
        self.conversation_history.clear()


class AgentRouter:
    def __init__(self):
        self.agents: dict[str, ChatAgent] = {}
        self.debug_agent = None
        self.review_agent = None
        self.test_agent = None
        self.sql_agent = None
        self.research_agent = None
        self.project_agent = None
        self.github_agent = None
        self.devops_agent = None
        self.security_agent = None
        self.docs_agent = None
        self.workflow_agent = None
        self.default_agent: ChatAgent | None = None

    def create_agent(self, name: str, project_path: str | None = None) -> ChatAgent:
        from app.agents.debug_agent import DebugAgent
        from app.agents.review_agent import CodeReviewAgent
        from app.agents.test_agent import TestAgent
        from app.agents.sql_agent import SQLAgent
        from app.agents.research_agent import ResearchAgent
        from app.agents.project_agent import ProjectManagerAgent
        from app.agents.github_agent import GitHubAgent
        from app.agents.devops_agent import DevOpsAgent
        from app.agents.security_agent import SecurityScanner
        from app.agents.docs_agent import DocumentationGenerator
        from app.agents.workflow_agent import WorkflowAgent

        agent = ChatAgent(project_path)
        self.agents[name] = agent

        if project_path:
            self.debug_agent = DebugAgent(project_path)
            self.review_agent = CodeReviewAgent(project_path)
            self.test_agent = TestAgent(project_path)
            self.sql_agent = SQLAgent(project_path)
            self.devops_agent = DevOpsAgent(project_path)
            self.security_agent = SecurityScanner(project_path)
            self.docs_agent = DocumentationGenerator(project_path)
        else:
            self.sql_agent = SQLAgent()
            self.devops_agent = DevOpsAgent()
            self.security_agent = SecurityScanner()
            self.docs_agent = DocumentationGenerator()
        
        self.research_agent = ResearchAgent()
        self.project_agent = ProjectManagerAgent()
        self.github_agent = GitHubAgent()
        self.workflow_agent = WorkflowAgent()

        if not self.default_agent:
            self.default_agent = agent
        return agent

    def get_agent(self, name: str) -> ChatAgent | None:
        return self.agents.get(name)

    def get_debug_agent(self):
        return self.debug_agent

    def get_review_agent(self):
        return self.review_agent

    def get_test_agent(self):
        return self.test_agent

    def get_sql_agent(self):
        return self.sql_agent

    def get_research_agent(self):
        return self.research_agent

    def get_project_agent(self):
        return self.project_agent

    def get_github_agent(self):
        return self.github_agent

    def get_devops_agent(self):
        return self.devops_agent

    def get_security_agent(self):
        return self.security_agent

    def get_docs_agent(self):
        return self.docs_agent

    def get_workflow_agent(self):
        return self.workflow_agent

    def get_default(self) -> ChatAgent | None:
        return self.default_agent

    def get_default(self) -> ChatAgent | None:
        return self.default_agent


router = AgentRouter()