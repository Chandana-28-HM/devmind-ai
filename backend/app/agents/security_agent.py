import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ai.brain import brain
from app.ai.providers import LLMMessage


@dataclass
class Vulnerability:
    id: str
    title: str
    severity: str  # critical, high, medium, low, info
    package: str
    version: str
    fixed_version: str | None
    description: str
    cve: str | None
    cwe: str | None
    reference: str | None


@dataclass
class SASTFinding:
    file: str
    line: int
    column: int | None
    rule_id: str
    severity: str
    message: str
    code: str
    category: str  # security, bug, performance, style


@dataclass
class SecretFinding:
    file: str
    line: int
    type: str  # api_key, password, token, secret, private_key
    value: str
    entropy: float


@dataclass
class SecurityReport:
    project_path: str
    vulnerabilities: list[Vulnerability]
    sast_findings: list[SASTFinding]
    secrets: list[SecretFinding]
    summary: dict[str, int]


class SecurityScanner:
    def __init__(self, project_path: str | None = None):
        self.project_path = Path(project_path).resolve() if project_path else None

    def set_project(self, project_path: str):
        self.project_path = Path(project_path).resolve()

    def scan_dependencies(self) -> list[Vulnerability]:
        if not self.project_path:
            return []

        vulns = []

        # Python: pip-audit or safety
        if (self.project_path / "requirements.txt").exists():
            vulns.extend(self._scan_python_deps())

        # Node.js: npm audit
        if (self.project_path / "package.json").exists():
            vulns.extend(self._scan_nodejs_deps())

        # Go: govulncheck
        if (self.project_path / "go.mod").exists():
            vulns.extend(self._scan_go_deps())

        # Rust: cargo audit
        if (self.project_path / "Cargo.toml").exists():
            vulns.extend(self._scan_rust_deps())

        return vulns

    def _scan_python_deps(self) -> list[Vulnerability]:
        vulns = []
        try:
            result = subprocess.run(
                ["pip-audit", "-r", "requirements.txt", "-f", "json"],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.stdout:
                data = json.loads(result.stdout)
                for vuln in data.get("vulnerabilities", []):
                    vulns.append(Vulnerability(
                        id=vuln.get("id", ""),
                        title=vuln.get("name", ""),
                        severity=vuln.get("severity", "medium").lower(),
                        package=vuln.get("package", ""),
                        version=vuln.get("installed_version", ""),
                        fixed_version=vuln.get("fixed_version"),
                        description=vuln.get("description", ""),
                        cve=vuln.get("id") if vuln.get("id", "").startswith("CVE") else None,
                        cwe=None,
                        reference=vuln.get("references", [None])[0],
                    ))
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            # Fallback: check requirements.txt against known patterns
            vulns.extend(self._check_python_requirements_patterns())
        return vulns

    def _check_python_requirements_patterns(self) -> list[Vulnerability]:
        vulns = []
        req_file = self.project_path / "requirements.txt"
        if not req_file.exists():
            return vulns

        content = req_file.read_text()
        outdated_patterns = {
            "django<4": ("django", "Upgrade to Django 4.x for security fixes"),
            "flask<2": ("flask", "Upgrade to Flask 2.x for security fixes"),
            "requests<2.28": ("requests", "Upgrade requests for security fixes"),
            "urllib3<1.26": ("urllib3", "Upgrade urllib3 for security fixes"),
            "pyyaml<6": ("pyyaml", "Upgrade PyYAML for security fixes"),
        }

        for pattern, (pkg, msg) in outdated_patterns.items():
            if re.search(pattern, content, re.IGNORECASE):
                vulns.append(Vulnerability(
                    id=f"OUTDATED-{pkg}",
                    title=f"Outdated {pkg}",
                    severity="medium",
                    package=pkg,
                    version="unknown",
                    fixed_version="latest",
                    description=msg,
                    cve=None,
                    cwe=None,
                    reference=None,
                ))
        return vulns

    def _scan_nodejs_deps(self) -> list[Vulnerability]:
        vulns = []
        try:
            result = subprocess.run(
                ["npm", "audit", "--json"],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.stdout:
                data = json.loads(result.stdout)
                for vuln in data.get("vulnerabilities", {}).values():
                    vulns.append(Vulnerability(
                        id=vuln.get("name", ""),
                        title=vuln.get("title", ""),
                        severity=vuln.get("severity", "medium"),
                        package=vuln.get("name", ""),
                        version=vuln.get("version", ""),
                        fixed_version=vuln.get("fixAvailable", {}).get("version"),
                        description=vuln.get("url", ""),
                        cve=vuln.get("cves", [None])[0],
                        cwe=vuln.get("cwe"),
                        reference=vuln.get("url"),
                    ))
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            pass
        return vulns

    def _scan_go_deps(self) -> list[Vulnerability]:
        vulns = []
        try:
            result = subprocess.run(
                ["govulncheck", "-json", "./..."],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.stdout:
                for line in result.stdout.strip().split("\n"):
                    data = json.loads(line)
                    if data.get("finding"):
                        f = data["finding"]
                        vulns.append(Vulnerability(
                            id=f.get("osv", ""),
                            title=f.get("title", ""),
                            severity=f.get("severity", "medium"),
                            package=f.get("module", ""),
                            version=f.get("version", ""),
                            fixed_version=f.get("fixed_version"),
                            description=f.get("description", ""),
                            cve=f.get("osv") if f.get("osv", "").startswith("CVE") else None,
                            cwe=None,
                            reference=f.get("references", [None])[0],
                        ))
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            pass
        return vulns

    def _scan_rust_deps(self) -> list[Vulnerability]:
        vulns = []
        try:
            result = subprocess.run(
                ["cargo", "audit", "--json"],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.stdout:
                data = json.loads(result.stdout)
                for vuln in data.get("vulnerabilities", {}).get("list", []):
                    vulns.append(Vulnerability(
                        id=vuln.get("id", ""),
                        title=vuln.get("package", ""),
                        severity=vuln.get("severity", "medium"),
                        package=vuln.get("package", ""),
                        version=vuln.get("version", ""),
                        fixed_version=vuln.get("patched", [None])[0],
                        description=vuln.get("description", ""),
                        cve=vuln.get("id") if vuln.get("id", "").startswith("CVE") else None,
                        cwe=None,
                        reference=vuln.get("references", [None])[0],
                    ))
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            pass
        return vulns

    def scan_sast(self) -> list[SASTFinding]:
        if not self.project_path:
            return []

        findings = []
        extensions = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs", ".php", ".rb"}

        for file_path in self.project_path.rglob("*"):
            if not file_path.is_file():
                continue
            if file_path.suffix not in extensions:
                continue
            if any(part in {"__pycache__", ".git", "node_modules", ".venv", "venv", "dist", "build"} for part in file_path.parts):
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                rel_path = file_path.relative_to(self.project_path).as_posix()
                findings.extend(self._analyze_file(rel_path, content))
            except Exception:
                continue

        return findings

    def _analyze_file(self, file_path: str, content: str) -> list[SASTFinding]:
        findings = []
        lines = content.splitlines()

        for i, line in enumerate(lines, 1):
            # Security patterns
            patterns = [
                # SQL Injection
                (r"execute\s*\([^)]*%[^)]*\)", "sql-injection", "high", "Potential SQL injection via string formatting"),
                (r"cursor\.execute\s*\([^)]*\+[^)]*\)", "sql-injection", "high", "SQL injection via string concatenation"),
                (r"query\s*=\s*[\"'].*\+.*[\"']", "sql-injection", "high", "Dynamic SQL query construction"),
                
                # Command Injection
                (r"subprocess\.(run|call|Popen).*shell\s*=\s*True", "command-injection", "critical", "Shell injection risk"),
                (r"os\.system\s*\(", "command-injection", "critical", "Command injection via os.system"),
                (r"eval\s*\(", "code-injection", "critical", "Code injection via eval"),
                (r"exec\s*\(", "code-injection", "critical", "Code injection via exec"),
                
                # Hardcoded Secrets
                (r"(password|secret|api[_-]?key|token)\s*=\s*[\"'][^\"']{8,}[\"']", "hardcoded-secret", "high", "Hardcoded secret detected"),
                (r"[\"']?(?:aws|gcp|azure)[_-]?(?:access|secret)[_-]?key[\"']?\s*=\s*[\"'][^\"']+[\"']", "hardcoded-secret", "critical", "Cloud provider credentials"),
                (r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----", "private-key", "critical", "Private key in source code"),
                
                # Weak Crypto
                (r"md5\s*\(", "weak-crypto", "medium", "MD5 is cryptographically broken"),
                (r"sha1\s*\(", "weak-crypto", "low", "SHA1 is weak"),
                (r"random\.random\(\)", "weak-random", "low", "Use secrets module for crypto"),
                (r"pickle\.loads?", "unsafe-deserialization", "high", "Unsafe deserialization with pickle"),
                (r"yaml\.load\s*\(", "unsafe-yaml", "medium", "Use yaml.safe_load()"),
                
                # Path Traversal
                (r"open\s*\([^)]*\.\.[^)]*\)", "path-traversal", "medium", "Potential path traversal"),
                
                # XSS
                (r"dangerouslySetInnerHTML", "xss", "high", "Potential XSS via dangerouslySetInnerHTML"),
                (r"innerHTML\s*=", "xss", "medium", "Potential XSS via innerHTML"),
                
                # Debug/Production
                (r"console\.log\s*\(", "debug-code", "info", "Console.log in production code"),
                (r"print\s*\(", "debug-code", "info", "Print statement in production code"),
                (r"debugger;", "debug-code", "info", "Debugger statement"),
                
                # Error Handling
                (r"except\s*:", "bare-except", "medium", "Bare except catches all exceptions"),
                (r"except\s+Exception\s*:", "broad-except", "low", "Catching broad Exception"),
            ]

            for pattern, rule_id, severity, message in patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    findings.append(SASTFinding(
                        file=file_path,
                        line=i,
                        column=line.find(re.search(pattern, line, re.IGNORECASE).group()) if re.search(pattern, line, re.IGNORECASE) else 0,
                        rule_id=rule_id,
                        severity=severity,
                        message=message,
                        code=line.strip()[:100],
                        category=self._get_category(rule_id),
                    ))

        return findings

    def _get_category(self, rule_id: str) -> str:
        categories = {
            "sql-injection": "security",
            "command-injection": "security",
            "code-injection": "security",
            "hardcoded-secret": "security",
            "private-key": "security",
            "weak-crypto": "security",
            "weak-random": "security",
            "unsafe-deserialization": "security",
            "unsafe-yaml": "security",
            "path-traversal": "security",
            "xss": "security",
            "debug-code": "style",
            "bare-except": "bug",
            "broad-except": "bug",
        }
        return categories.get(rule_id, "security")

    def scan_secrets(self) -> list[SecretFinding]:
        if not self.project_path:
            return []

        secrets = []
        entropy_threshold = 3.5

        patterns = [
            (r"(?i)(api[_-]?key|apikey)\s*[=:]\s*[\"']?([a-zA-Z0-9_\-]{20,})[\"']?", "api_key"),
            (r"(?i)(secret|password|passwd)\s*[=:]\s*[\"']?([a-zA-Z0-9_\-!@#$%^&*]{8,})[\"']?", "password"),
            (r"(?i)(token|auth[_-]?token)\s*[=:]\s*[\"']?([a-zA-Z0-9_\-]{20,})[\"']?", "token"),
            (r"(?i)(private[_-]?key)\s*[=:]\s*[\"']?([a-zA-Z0-9_\-]{40,})[\"']?", "private_key"),
            (r"[\"']?(?:aws|AWS)[_-]?(?:access|secret)[_-]?key[\"']?\s*[=:]\s*[\"']?([A-Z0-9]{20})[\"']?", "aws_key"),
            (r"[\"']?(?:gh|github)[_-]?(?:token|pat)[\"']?\s*[=:]\s*[\"']?([a-zA-Z0-9_]{30,})[\"']?", "github_token"),
            (r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", "private_key"),
        ]

        for file_path in self.project_path.rglob("*"):
            if not file_path.is_file():
                continue
            if file_path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".tar", ".gz"}:
                continue
            if any(part in {"__pycache__", ".git", "node_modules", ".venv", "venv", "dist", "build", ".next"} for part in file_path.parts):
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                rel_path = file_path.relative_to(self.project_path).as_posix()

                for pattern, secret_type in patterns:
                    for match in re.finditer(pattern, content, re.MULTILINE):
                        line_num = content[:match.start()].count("\n") + 1
                        value = match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1)
                        entropy = self._calculate_entropy(value)
                        
                        if entropy >= entropy_threshold or secret_type in {"private_key", "aws_key", "github_token"}:
                            secrets.append(SecretFinding(
                                file=rel_path,
                                line=line_num,
                                type=secret_type,
                                value=value[:20] + "..." if len(value) > 20 else value,
                                entropy=entropy,
                            ))
            except Exception:
                continue

        return secrets

    def _calculate_entropy(self, s: str) -> float:
        import math
        if not s:
            return 0
        freq = {}
        for c in s:
            freq[c] = freq.get(c, 0) + 1
        entropy = 0
        for count in freq.values():
            p = count / len(s)
            entropy -= p * math.log2(p)
        return entropy

    def generate_report(self) -> SecurityReport:
        if not self.project_path:
            return SecurityReport(
                project_path="",
                vulnerabilities=[],
                sast_findings=[],
                secrets=[],
                summary={},
            )

        vulns = self.scan_dependencies()
        sast = self.scan_sast()
        secrets = self.scan_secrets()

        summary = {
            "vulnerabilities": len(vulns),
            "critical": sum(1 for v in vulns if v.severity == "critical"),
            "high": sum(1 for v in vulns if v.severity == "high"),
            "medium": sum(1 for v in vulns if v.severity == "medium"),
            "low": sum(1 for v in vulns if v.severity == "low"),
            "sast_findings": len(sast),
            "sast_critical": sum(1 for s in sast if s.severity == "critical"),
            "sast_high": sum(1 for s in sast if s.severity == "high"),
            "sast_medium": sum(1 for s in sast if s.severity == "medium"),
            "sast_low": sum(1 for s in sast if s.severity == "low"),
            "secrets": len(secrets),
            "secrets_critical": sum(1 for s in secrets if s.type in {"private_key", "aws_key", "github_token"}),
        }

        return SecurityReport(
            project_path=str(self.project_path),
            vulnerabilities=vulns,
            sast_findings=sast,
            secrets=secrets,
            summary=summary,
        )

    async def ai_security_review(self, file_path: str, content: str) -> list[SASTFinding]:
        prompt = f"""Security review of this code:

File: {file_path}
```{Path(file_path).suffix[1:] or 'text'}
{content}
```

Find security vulnerabilities. Return JSON array:
[{{
  "file": "{file_path}",
  "line": 10,
  "rule_id": "sql-injection",
  "severity": "high",
  "message": "Description",
  "code": "code snippet",
  "category": "security"
}}]"""

        messages = [
            LLMMessage(role="system", content="You are a security auditor. Find real vulnerabilities. Return only valid JSON array."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.1)
            data = json.loads(response.content)
            return [SASTFinding(**item) for item in data]
        except Exception:
            return []