import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ai.brain import brain
from app.ai.providers import LLMMessage

# Lazy import to avoid circular dependency
def _get_chat_agent():
    from app.agents.chat_agent import ChatAgent
    return ChatAgent


@dataclass
class DebugResult:
    likely_file: str | None
    problem: str
    suggested_fix: str
    confidence: int
    context_lines: list[str] | None = None


class DebugAgent:
    def __init__(self, project_path: str | None = None):
        self.project_path = Path(project_path).resolve() if project_path else None
        ChatAgent = _get_chat_agent()
        self.chat_agent = ChatAgent(project_path) if project_path else None
        if self.chat_agent:
            self.chat_agent.scan_project()

    def set_project(self, project_path: str) -> None:
        self.project_path = Path(project_path).resolve()
        ChatAgent = _get_chat_agent()
        self.chat_agent = ChatAgent(project_path)
        self.chat_agent.scan_project()

    def analyze_error(
        self,
        error_message: str,
        stack_trace: str | None = None,
        file_context: str | None = None,
    ) -> DebugResult:
        if not self.chat_agent or not self.chat_agent.project_context:
            return DebugResult(
                likely_file=None,
                problem="No project loaded",
                suggested_fix="Load a project first using the project API",
                confidence=0,
            )

        error_lower = error_message.lower()

        patterns = [
            (r"cannot read propert(?:y|ies) of (?:undefined|null)", "Accessing property on undefined/null"),
            (r"typeerror:.*is not a function", "Calling non-function as function"),
            (r"referenceerror:.*is not defined", "Using undefined variable"),
            (r"syntaxerror:", "Syntax error in code"),
            (r"importerror:|modulenotfounderror:", "Missing import/module"),
            (r"attributeerror:.*object has no attribute", "Missing attribute on object"),
            (r"keyerror:", "Missing dictionary key"),
            (r"indexerror:", "Index out of range"),
            (r"null pointer|npe", "Null pointer exception"),
            (r"segmentation fault|segfault", "Memory access violation"),
        ]

        matched_pattern = None
        for pattern, desc in patterns:
            if re.search(pattern, error_lower):
                matched_pattern = desc
                break

        file_match = None
        if stack_trace:
            file_patterns = [
                r'file "([^"]+)", line (\d+)',
                r"at ([\w/\\.-]+\.\w+):(\d+)",
                r"([\w/\\.-]+\.(?:py|js|ts|jsx|tsx)):(\d+)",
            ]
            for pattern in file_patterns:
                matches = re.findall(pattern, stack_trace)
                if matches:
                    file_match = matches[0]
                    break

        likely_file = None
        context_lines = None
        if file_match:
            if isinstance(file_match, tuple):
                file_path = file_match[0]
                line_num = int(file_match[1]) if len(file_match) > 1 else 1
            else:
                file_path = file_match
                line_num = 1

            if self.project_path:
                full_path = self.project_path / file_path
                if full_path.exists():
                    likely_file = file_path
                    try:
                        lines = full_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                        start = max(0, line_num - 5)
                        end = min(len(lines), line_num + 5)
                        context_lines = [f"{i+1}: {lines[i]}" for i in range(start, end)]
                    except Exception:
                        pass

        if not likely_file and self.chat_agent:
            likely_file = self._guess_file_from_error(error_message)

        return DebugResult(
            likely_file=likely_file,
            problem=matched_pattern or "Unknown error type",
            suggested_fix=self._generate_fix(error_message, matched_pattern, file_context),
            confidence=self._calculate_confidence(matched_pattern, file_match is not None),
            context_lines=context_lines,
        )

    def _guess_file_from_error(self, error: str) -> str | None:
        if not self.chat_agent or not self.chat_agent.project_context:
            return None

        error_lower = error.lower()
        keywords = {
            "auth": ["auth", "login", "session", "token", "jwt"],
            "db": ["database", "sql", "query", "connection", "migration"],
            "api": ["route", "endpoint", "handler", "request", "response"],
            "component": ["component", "render", "props", "state", "hook"],
            "config": ["config", "settings", "env", "environment"],
        }

        files = self.chat_agent.project_context.get_file_list()
        scored = []

        for file in files:
            score = 0
            file_lower = file.lower()
            for category, kws in keywords.items():
                if any(kw in error_lower for kw in kws):
                    if any(kw in file_lower for kw in kws):
                        score += 10
            if score > 0:
                scored.append((score, file))

        if scored:
            scored.sort(reverse=True)
            return scored[0][1]

        return files[0] if files else None

    def _generate_fix(self, error: str, pattern: str | None, context: str | None) -> str:
        fixes = {
            "Accessing property on undefined/null": """
Add null checks before accessing properties:
```python
# Before
user.profile.name

# After
user?.profile?.name
# or
if user and user.profile:
    name = user.profile.name
```""",
            "Calling non-function as function": """
Check if the value is callable before calling:
```python
# Before
result = someValue()

# After
if callable(someValue):
    result = someValue()
```""",
            "Using undefined variable": """
Ensure variable is defined before use:
```python
# Before
print(x)

# After
x = get_value()
print(x)
```""",
            "Missing import/module": """
Install the missing package or fix the import:
```bash
pip install package_name
# or
from correct_module import ClassName
```""",
            "Missing attribute on object": """
Check if attribute exists or use getattr:
```python
# Before
obj.attr

# After
getattr(obj, 'attr', default_value)
# or
hasattr(obj, 'attr') and obj.attr
```""",
            "Missing dictionary key": """
Use .get() or check key existence:
```python
# Before
value = dict['key']

# After
value = dict.get('key', default_value)
```""",
        }

        base_fix = fixes.get(pattern, "Analyze the error context and apply appropriate fix")

        if context:
            return f"{base_fix}\n\nContext provided:\n{context[:500]}"

        return base_fix

    def _calculate_confidence(self, pattern: str | None, has_stack_trace: bool) -> int:
        confidence = 50
        if pattern:
            confidence += 30
        if has_stack_trace:
            confidence += 20
        return min(confidence, 95)

    async def analyze_with_ai(
        self,
        error_message: str,
        stack_trace: str | None = None,
        file_content: str | None = None,
    ) -> DebugResult:
        if not self.chat_agent or not self.chat_agent.project_context:
            return DebugResult(
                likely_file=None,
                problem="No project loaded",
                suggested_fix="Load a project first",
                confidence=0,
            )

        context = self.chat_agent.get_project_summary()
        if file_content:
            context += f"\n\nFile content:\n{file_content}"

        prompt = f"""Analyze this error and provide a fix:

Error: {error_message}
{f"Stack trace: {stack_trace}" if stack_trace else ""}

Project context: {context}

Provide:
1. Most likely file causing the issue
2. Root cause explanation
3. Specific code fix
4. Confidence (0-100)"""

        messages = [
            LLMMessage(role="system", content="You are an expert debugger. Analyze errors and provide precise fixes with file references."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.3)
            content = response.content

            likely_file = None
            for line in content.split("\n"):
                if "file" in line.lower() and (".py" in line or ".js" in line or ".ts" in line):
                    for word in line.split():
                        if "." in word and any(word.endswith(ext) for ext in [".py", ".js", ".ts", ".jsx", ".tsx"]):
                            likely_file = word.strip(":`'\"")
                            break

            return DebugResult(
                likely_file=likely_file,
                problem="AI-analyzed error",
                suggested_fix=content,
                confidence=85,
            )
        except Exception as e:
            return DebugResult(
                likely_file=None,
                problem="AI analysis failed",
                suggested_fix=f"Error: {e}",
                confidence=0,
            )

    async def auto_fix(
        self,
        error_message: str,
        stack_trace: str | None = None,
    ) -> dict[str, Any]:
        result = await self.analyze_with_ai(error_message, stack_trace)

        if not result.likely_file or not self.chat_agent:
            return {"success": False, "error": "Could not identify file to fix"}

        file_content = self.chat_agent.project_context.get_file(result.likely_file)
        if not file_content:
            return {"success": False, "error": f"File not found: {result.likely_file}"}

        fix_prompt = f"""Given this error and file content, provide ONLY the fixed file content.

Error: {error_message}
{f"Stack trace: {stack_trace}" if stack_trace else ""}

File: {result.likely_file}
Current content:
{file_content}

Return the complete fixed file content only, no explanations."""

        messages = [
            LLMMessage(role="system", content="You are a code fixer. Return only the corrected file content."),
            LLMMessage(role="user", content=fix_prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.2)
            fixed_content = response.content

            return {
                "success": True,
                "file": result.likely_file,
                "original": file_content,
                "fixed": fixed_content,
                "confidence": result.confidence,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}