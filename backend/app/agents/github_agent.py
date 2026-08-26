import base64
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.ai.brain import brain
from app.ai.providers import LLMMessage


@dataclass
class PRFile:
    filename: str
    status: str  # added, modified, removed
    additions: int
    deletions: int
    patch: str | None = None


@dataclass
class PRReview:
    pr_number: int
    repo: str
    summary: str
    issues: list[dict]
    suggestions: list[str]
    risk_level: str  # low, medium, high
    files_reviewed: int
    lines_changed: int


@dataclass
class IssueTriage:
    issue_number: int
    repo: str
    title: str
    labels: list[str]
    priority: str
    category: str
    suggested_assignee: str | None
    estimated_effort: str
    similar_issues: list[int]


@dataclass
class GitHubAgent:
    token: str | None = None
    base_url: str = "https://api.github.com"

    def set_token(self, token: str):
        self.token = token

    def _get_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "DevMind-AI",
        }
        if self.token:
            headers["Authorization"] = f"token {self.token}"
        return headers

    async def get_pr_files(self, repo: str, pr_number: int) -> list[PRFile]:
        if not self.token:
            return []

        import httpx
        async with httpx.AsyncClient(headers=self._get_headers()) as client:
            response = await client.get(
                f"{self.base_url}/repos/{repo}/pulls/{pr_number}/files"
            )
            if response.status_code != 200:
                return []

            files = []
            for f in response.json():
                files.append(PRFile(
                    filename=f["filename"],
                    status=f["status"],
                    additions=f["additions"],
                    deletions=f["deletions"],
                    patch=f.get("patch"),
                ))
            return files

    async def analyze_pr(
        self,
        repo: str,
        pr_number: int,
    ) -> PRReview:
        files = await self.get_pr_files(repo, pr_number)
        
        if not files:
            return PRReview(
                pr_number=pr_number,
                repo=repo,
                summary="Could not fetch PR files (no token or API error)",
                issues=[],
                suggestions=["Configure GitHub token in settings"],
                risk_level="unknown",
                files_reviewed=0,
                lines_changed=0,
            )

        total_additions = sum(f.additions for f in files)
        total_deletions = sum(f.deletions for f in files)

        patches = []
        for f in files[:10]:
            if f.patch:
                patches.append(f"File: {f.filename}\n{f.patch[:2000]}")

        prompt = f"""Review this GitHub PR:

Repository: {repo}
PR: #{pr_number}
Files changed: {len(files)}
Lines added: {total_additions}
Lines removed: {total_deletions}

Code changes:
{chr(10).join(patches)}

Analyze for:
1. Security vulnerabilities
2. Bugs and logic errors
3. Performance issues
4. Code style/maintainability
5. Test coverage gaps
6. Breaking changes

Return JSON:
{{
  "summary": "Overall assessment",
  "issues": [
    {{"file": "...", "line": 10, "severity": "high", "category": "security", "message": "...", "suggestion": "..."}}
  ],
  "suggestions": ["suggestion 1", "suggestion 2"],
  "risk_level": "low|medium|high"
}}"""

        messages = [
            LLMMessage(role="system", content="You are a senior code reviewer. Find real issues in PR changes. Return valid JSON only."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.2)
            import json
            data = json.loads(response.content)

            return PRReview(
                pr_number=pr_number,
                repo=repo,
                summary=data.get("summary", ""),
                issues=data.get("issues", []),
                suggestions=data.get("suggestions", []),
                risk_level=data.get("risk_level", "medium"),
                files_reviewed=len(files),
                lines_changed=total_additions + total_deletions,
            )
        except Exception as e:
            return PRReview(
                pr_number=pr_number,
                repo=repo,
                summary=f"Analysis failed: {e}",
                issues=[],
                suggestions=[],
                risk_level="unknown",
                files_reviewed=len(files),
                lines_changed=total_additions + total_deletions,
            )

    async def triage_issue(
        self,
        repo: str,
        issue_number: int,
    ) -> IssueTriage:
        if not self.token:
            return IssueTriage(
                issue_number=issue_number,
                repo=repo,
                title="No token configured",
                labels=[],
                priority="unknown",
                category="unknown",
                suggested_assignee=None,
                estimated_effort="unknown",
                similar_issues=[],
            )

        import httpx
        async with httpx.AsyncClient(headers=self._get_headers()) as client:
            response = await client.get(
                f"{self.base_url}/repos/{repo}/issues/{issue_number}"
            )
            if response.status_code != 200:
                return IssueTriage(
                    issue_number=issue_number,
                    repo=repo,
                    title="Issue not found",
                    labels=[],
                    priority="unknown",
                    category="unknown",
                    suggested_assignee=None,
                    estimated_effort="unknown",
                    similar_issues=[],
                )

            issue = response.json()
            title = issue["title"]
            body = issue.get("body", "")
            labels = [l["name"] for l in issue.get("labels", [])]

        prompt = f"""Triage this GitHub issue:

Repository: {repo}
Issue: #{issue_number}
Title: {title}
Labels: {labels}
Description: {body[:2000]}

Determine:
1. Priority (critical/high/medium/low)
2. Category (bug/feature/enhancement/docs/question/security/performance)
3. Estimated effort (small/medium/large/xl)
4. Suggested labels to add
5. Whether it's a duplicate (check for keywords)

Return JSON:
{{
  "priority": "high",
  "category": "bug",
  "estimated_effort": "medium",
  "suggested_labels": ["bug", "backend"],
  "suggested_assignee": "team-backend",
  "is_duplicate": false,
  "similar_issue_numbers": []
}}"""

        messages = [
            LLMMessage(role="system", content="You are a GitHub issue triager. Categorize and prioritize issues accurately. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.2)
            import json
            data = json.loads(response.content)

            return IssueTriage(
                issue_number=issue_number,
                repo=repo,
                title=title,
                labels=labels,
                priority=data.get("priority", "medium"),
                category=data.get("category", "unknown"),
                suggested_assignee=data.get("suggested_assignee"),
                estimated_effort=data.get("estimated_effort", "medium"),
                similar_issues=data.get("similar_issue_numbers", []),
            )
        except Exception as e:
            return IssueTriage(
                issue_number=issue_number,
                repo=repo,
                title=title,
                labels=labels,
                priority="unknown",
                category="unknown",
                suggested_assignee=None,
                estimated_effort="unknown",
                similar_issues=[],
            )

    async def generate_pr_description(
        self,
        repo: str,
        pr_number: int,
    ) -> str:
        files = await self.get_pr_files(repo, pr_number)
        
        changes = []
        for f in files:
            changes.append(f"- {f.filename}: +{f.additions}/-{f.deletions} ({f.status})")

        prompt = f"""Generate a comprehensive PR description:

Repository: {repo}
PR: #{pr_number}
Changes:
{chr(10).join(changes[:20])}

Write a PR description with:
1. What this PR does
2. Why these changes were needed
3. How to test
4. Breaking changes (if any)
5. Related issues"""

        messages = [
            LLMMessage(role="system", content="You write clear, professional PR descriptions. Use markdown formatting."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.4)
            return response.content
        except Exception:
            return "Could not generate PR description."

    async def find_similar_issues(
        self,
        repo: str,
        query: str,
        max_results: int = 5,
    ) -> list[dict]:
        if not self.token:
            return []

        import httpx
        async with httpx.AsyncClient(headers=self._get_headers()) as client:
            response = await client.get(
                f"{self.base_url}/search/issues",
                params={
                    "q": f"repo:{repo} {query}",
                    "sort": "updated",
                    "order": "desc",
                    "per_page": max_results,
                }
            )
            if response.status_code != 200:
                return []

            items = response.json().get("items", [])
            return [
                {
                    "number": item["number"],
                    "title": item["title"],
                    "state": item["state"],
                    "labels": [l["name"] for l in item["labels"]],
                    "url": item["html_url"],
                }
                for item in items
            ]

    def parse_patch(self, patch: str) -> list[dict]:
        changes = []
        current_file = None
        line_num = 0

        for line in patch.split("\n"):
            if line.startswith("+++ b/"):
                current_file = line[6:]
            elif line.startswith("@@"):
                match = re.search(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
                if match:
                    line_num = int(match.group(1))
            elif line.startswith("+") and not line.startswith("+++"):
                changes.append({
                    "file": current_file,
                    "line": line_num,
                    "type": "addition",
                    "content": line[1:],
                })
                line_num += 1
            elif line.startswith("-") and not line.startswith("---"):
                changes.append({
                    "file": current_file,
                    "line": line_num,
                    "type": "deletion",
                    "content": line[1:],
                })
            elif not line.startswith("@@"):
                line_num += 1

        return changes