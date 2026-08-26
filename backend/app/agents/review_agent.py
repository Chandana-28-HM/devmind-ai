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
class CodeIssue:
    severity: str  # critical, high, medium, low, info
    category: str  # security, performance, style, bug, maintainability
    file: str
    line: int | None
    message: str
    suggestion: str
    code_snippet: str | None = None


class CodeReviewAgent:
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

    def scan_file(self, file_path: str, content: str) -> list[CodeIssue]:
        issues = []
        lines = content.splitlines()

        for i, line in enumerate(lines, 1):
            issues.extend(self._check_security(line, file_path, i))
            issues.extend(self._check_bugs(line, file_path, i))
            issues.extend(self._check_performance(line, file_path, i))
            issues.extend(self._check_style(line, file_path, i))

        return issues

    def _check_security(self, line: str, file: str, line_num: int) -> list[CodeIssue]:
        issues = []
        line_lower = line.lower().strip()

        patterns = [
            (r"exec\s*\(", "critical", "Code injection via exec()"),
            (r"eval\s*\(", "critical", "Code injection via eval()"),
            (r"subprocess\.(run|call|popen).*shell\s*=\s*true", "high", "Shell injection risk"),
            (r"sql\s*=\s*[\"'].*%.*[\"']", "high", "Potential SQL injection"),
            (r"query\s*=\s*[\"'].*\+.*[\"']", "high", "String concatenation in query"),
            (r"password\s*=\s*[\"'][^\"']+[\"']", "high", "Hardcoded password"),
            (r"api[_-]?key\s*=\s*[\"'][^\"']+[\"']", "high", "Hardcoded API key"),
            (r"secret\s*=\s*[\"'][^\"']+[\"']", "high", "Hardcoded secret"),
            (r"token\s*=\s*[\"'][^\"']+[\"']", "high", "Hardcoded token"),
            (r"pickle\.loads?", "medium", "Unsafe deserialization"),
            (r"yaml\.load\s*\(", "medium", "Unsafe YAML loading"),
            (r"random\.random\(\)", "low", "Weak random for security"),
        ]

        for pattern, severity, msg in patterns:
            if re.search(pattern, line_lower):
                issues.append(CodeIssue(
                    severity=severity,
                    category="security",
                    file=file,
                    line=line_num,
                    message=msg,
                    suggestion=self._get_security_fix(pattern),
                    code_snippet=line.strip()[:100],
                ))

        return issues

    def _check_bugs(self, line: str, file: str, line_num: int) -> list[CodeIssue]:
        issues = []
        line_stripped = line.strip()

        patterns = [
            (r"==\s*None|==\s*null", "medium", "Use 'is None' instead of '== None'"),
            (r"!=\s*None|!=\s*null", "medium", "Use 'is not None' instead of '!= None'"),
            (r"except\s*:", "medium", "Bare except catches all exceptions"),
            (r"except\s+Exception\s*:", "low", "Catching broad Exception"),
            (r"print\s*\(", "low", "Print statement in production code"),
            (r"console\.log\s*\(", "low", "Console.log in production code"),
            (r"TODO|FIXME|HACK", "info", "TODO/FIXME comment found"),
        ]

        for pattern, severity, msg in patterns:
            if re.search(pattern, line_stripped, re.IGNORECASE):
                issues.append(CodeIssue(
                    severity=severity,
                    category="bug",
                    file=file,
                    line=line_num,
                    message=msg,
                    suggestion=self._get_bug_fix(pattern),
                    code_snippet=line_stripped[:100],
                ))

        return issues

    def _check_performance(self, line: str, file: str, line_num: int) -> list[CodeIssue]:
        issues = []
        line_stripped = line.strip()

        patterns = [
            (r"for\s+\w+\s+in\s+range\s*\(\s*len\s*\(", "low", "Use enumerate() instead of range(len())"),
            (r"\.append\s*\(\s*.*\s*\)\s*in\s+loop", "low", "List comprehension may be faster"),
            (r"select\s+\*\s+from", "medium", "Avoid SELECT * in queries"),
        ]

        for pattern, severity, msg in patterns:
            if re.search(pattern, line_stripped, re.IGNORECASE):
                issues.append(CodeIssue(
                    severity=severity,
                    category="performance",
                    file=file,
                    line=line_num,
                    message=msg,
                    suggestion=self._get_perf_fix(pattern),
                    code_snippet=line_stripped[:100],
                ))

        return issues

    def _check_style(self, line: str, file: str, line_num: int) -> list[CodeIssue]:
        issues = []

        if len(line) > 120:
            issues.append(CodeIssue(
                severity="low",
                category="style",
                file=file,
                line=line_num,
                message=f"Line too long ({len(line)} chars)",
                suggestion="Break line into multiple lines",
                code_snippet=line[:100],
            ))

        if re.search(r"\t", line) and "python" in file.lower():
            issues.append(CodeIssue(
                severity="low",
                category="style",
                file=file,
                line=line_num,
                message="Tab character found (use spaces in Python)",
                suggestion="Replace tabs with 4 spaces",
                code_snippet=line[:100],
            ))

        return issues

    def _get_security_fix(self, pattern: str) -> str:
        fixes = {
            "exec": "Avoid exec(); use safer alternatives",
            "eval": "Avoid eval(); use ast.literal_eval() for literals",
            "shell.*true": "Use shell=False and pass args as list",
            "sql.*%": "Use parameterized queries: cursor.execute('SELECT * FROM t WHERE id=%s', (id,))",
            "query.*\+": "Use parameterized queries instead of string concatenation",
            "password": "Use environment variables or secret manager",
            "api_key": "Use environment variables or secret manager",
            "secret": "Use environment variables or secret manager",
            "token": "Use environment variables or secret manager",
            "pickle": "Use json or msgpack for serialization",
            "yaml.load": "Use yaml.safe_load()",
            "random.random": "Use secrets module for crypto: secrets.token_hex()",
        }
        for k, v in fixes.items():
            if k in pattern:
                return v
        return "Review for security implications"

    def _get_bug_fix(self, pattern: str) -> str:
        fixes = {
            "==\s*None": "Use 'is None' for identity comparison",
            "!=\s*None": "Use 'is not None' for identity comparison",
            "except\s*:": "Specify exception type: except ValueError:",
            "except\s+Exception": "Catch specific exceptions when possible",
            "print": "Use logging module instead",
            "console.log": "Use proper logging or remove for production",
            "TODO|FIXME|HACK": "Create issue ticket and track",
        }
        for k, v in fixes.items():
            if re.search(k, pattern):
                return v
        return "Review code logic"

    def _get_perf_fix(self, pattern: str) -> str:
        fixes = {
            "range.*len": "Use: for i, item in enumerate(items):",
            "append.*in.*loop": "Consider: [x for x in items if condition]",
            "select.*\*": "Select only needed columns: SELECT id, name FROM table",
        }
        for k, v in fixes.items():
            if re.search(k, pattern, re.IGNORECASE):
                return v
        return "Consider optimization"

    def review_project(self) -> dict[str, Any]:
        if not self.chat_agent or not self.chat_agent.project_context:
            return {"error": "No project loaded"}

        all_issues = []
        files = self.chat_agent.project_context.get_file_list()

        for file in files:
            content = self.chat_agent.project_context.get_file(file)
            if content:
                all_issues.extend(self.scan_file(file, content))

        by_severity = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        by_category = {}

        for issue in all_issues:
            by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1
            by_category[issue.category] = by_category.get(issue.category, 0) + 1

        return {
            "total_files": len(files),
            "total_issues": len(all_issues),
            "by_severity": by_severity,
            "by_category": by_category,
            "issues": [
                {
                    "severity": i.severity,
                    "category": i.category,
                    "file": i.file,
                    "line": i.line,
                    "message": i.message,
                    "suggestion": i.suggestion,
                    "code": i.code_snippet,
                }
                for i in all_issues
            ],
        }

    async def ai_review(self, file_path: str, content: str) -> list[CodeIssue]:
        if not self.chat_agent:
            return []

        prompt = f"""Review this code for issues:

File: {file_path}
```{Path(file_path).suffix[1:] or 'text'}
{content}
```

Find issues in these categories:
- Security vulnerabilities
- Bugs and logic errors
- Performance problems
- Code style and maintainability

For each issue, provide:
1. Severity (critical/high/medium/low/info)
2. Category
3. Line number (approximate)
4. Description
5. Suggested fix

Return as JSON array of issues."""

        messages = [
            LLMMessage(role="system", content="You are a senior code reviewer. Find real issues, not nits. Return valid JSON array."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.2)
            import json
            issues_data = json.loads(response.content)

            return [
                CodeIssue(
                    severity=i.get("severity", "medium"),
                    category=i.get("category", "maintainability"),
                    file=file_path,
                    line=i.get("line"),
                    message=i.get("message", ""),
                    suggestion=i.get("suggestion", ""),
                )
                for i in issues_data
            ]
        except Exception:
            return []