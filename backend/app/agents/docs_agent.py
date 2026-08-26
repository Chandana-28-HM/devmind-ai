import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ai.brain import brain
from app.ai.providers import LLMMessage


@dataclass
class DocSection:
    title: str
    content: str
    level: int = 1


@dataclass
class APIDoc:
    path: str
    method: str
    summary: str
    description: str
    parameters: list[dict]
    responses: dict
    examples: list[str]


@dataclass
class CodeDoc:
    file: str
    type: str  # function, class, method
    name: str
    signature: str
    docstring: str | None
    parameters: list[dict]
    returns: str | None
    examples: list[str]


@dataclass
class ProjectDocumentation:
    overview: str
    architecture: str
    setup: str
    usage: str
    api_docs: list[APIDoc]
    code_docs: list[CodeDoc]
    modules: list[dict]
    dependencies: dict[str, str]


class DocumentationGenerator:
    def __init__(self, project_path: str | None = None):
        self.project_path = Path(project_path).resolve() if project_path else None

    def set_project(self, project_path: str):
        self.project_path = Path(project_path).resolve()

    def generate(self, format: str = "markdown") -> str:
        if not self.project_path:
            return "No project loaded"

        docs = self._analyze_project()

        if format == "markdown":
            return self._to_markdown(docs)
        elif format == "html":
            return self._to_html(docs)
        elif format == "json":
            return json.dumps(docs.__dict__, default=str, indent=2)
        else:
            return self._to_markdown(docs)

    def _analyze_project(self) -> ProjectDocumentation:
        if not self.project_path:
            return ProjectDocumentation(
                overview="", architecture="", setup="", usage="",
                api_docs=[], code_docs=[], modules=[], dependencies={}
            )

        # Detect project structure
        modules = self._find_modules()
        dependencies = self._extract_dependencies()
        api_docs = self._extract_api_docs()
        code_docs = self._extract_code_docs()
        overview = self._generate_overview(modules, dependencies)
        architecture = self._generate_architecture(modules)
        setup = self._generate_setup(dependencies)
        usage = self._generate_usage(api_docs, code_docs)

        return ProjectDocumentation(
            overview=overview,
            architecture=architecture,
            setup=setup,
            usage=usage,
            api_docs=api_docs,
            code_docs=code_docs,
            modules=modules,
            dependencies=dependencies,
        )

    def _find_modules(self) -> list[dict]:
        modules = []
        for py_file in self.project_path.rglob("*.py"):
            if any(part in {"__pycache__", ".git", ".venv", "venv", "env", "node_modules", "dist", "build"} for part in py_file.parts):
                continue
            try:
                rel_path = py_file.relative_to(self.project_path).as_posix()
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(content)
                
                classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
                functions = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
                
                modules.append({
                    "file": rel_path,
                    "classes": classes,
                    "functions": functions,
                    "imports": self._extract_imports(tree),
                })
            except Exception:
                continue
        return modules

    def _extract_imports(self, tree: ast.AST) -> list[str]:
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                for alias in node.names:
                    imports.append(f"{module}.{alias.name}")
        return imports

    def _extract_dependencies(self) -> dict[str, str]:
        deps = {}
        for f in ["requirements.txt", "pyproject.toml", "package.json", "go.mod", "Cargo.toml"]:
            fpath = self.project_path / f
            if fpath.exists():
                deps[f] = fpath.read_text()[:2000]
        return deps

    def _extract_api_docs(self) -> list[APIDoc]:
        api_docs = []
        
        # FastAPI routes
        for py_file in self.project_path.rglob("*.py"):
            if any(part in {"__pycache__", ".git", ".venv", "venv", "env"} for part in py_file.parts):
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                if "@app." in content or "@router." in content:
                    rel = py_file.relative_to(self.project_path).as_posix()
                    api_docs.extend(self._parse_fastapi_routes(rel, content))
            except Exception:
                continue
        
        # Next.js API routes
        for ts_file in self.project_path.rglob("*.ts"):
            if any(part in {"__pycache__", ".git", ".venv", "venv", "env", "node_modules"} for part in ts_file.parts):
                continue
            try:
                content = ts_file.read_text(encoding="utf-8", errors="ignore")
                if "export async function" in content and ("GET" in content or "POST" in content):
                    rel = ts_file.relative_to(self.project_path).as_posix()
                    api_docs.extend(self._parse_nextjs_routes(rel, content))
            except Exception:
                continue

        return api_docs

    def _parse_fastapi_routes(self, file: str, content: str) -> list[APIDoc]:
        apis = []
        route_pattern = r'@(?:app|router)\.(get|post|put|patch|delete|head|options)\s*\(\s*["\']([^"\']+)["\']'
        
        for match in re.finditer(route_pattern, content):
            method = match.group(1).upper()
            path = match.group(2)
            
            # Find the function definition after the decorator
            func_start = match.end()
            func_match = re.search(r'async\s+def\s+(\w+)\s*\([^)]*\)', content[func_start:func_start+500])
            func_name = func_match.group(1) if func_match else "unknown"
            
            # Extract docstring
            docstring_match = re.search(r'"""(.*?)"""', content[func_start:func_start+1000], re.DOTALL)
            docstring = docstring_match.group(1).strip() if docstring_match else ""
            
            apis.append(APIDoc(
                path=path,
                method=method,
                summary=docstring.split("\n")[0] if docstring else func_name,
                description=docstring,
                parameters=[],
                responses={},
                examples=[],
            ))
        return apis

    def _parse_nextjs_routes(self, file: str, content: str) -> list[APIDoc]:
        apis = []
        # Extract HTTP methods from Next.js route handlers
        methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
        for method in methods:
            pattern = rf'export\s+async\s+function\s+{method}\s*\([^)]*\)'
            if re.search(pattern, content):
                rel_path = file.replace("/route.ts", "").replace("/route.js", "")
                apis.append(APIDoc(
                    path=rel_path or "/",
                    method=method,
                    summary=f"{method} handler",
                    description="",
                    parameters=[],
                    responses={},
                    examples=[],
                ))
        return apis

    def _extract_code_docs(self) -> list[CodeDoc]:
        docs = []
        
        for py_file in self.project_path.rglob("*.py"):
            if any(part in {"__pycache__", ".git", ".venv", "venv", "env"} for part in py_file.parts):
                continue
            try:
                rel = py_file.relative_to(self.project_path).as_posix()
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(content)
                
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                        docs.append(self._doc_from_function(rel, node))
                    elif isinstance(node, ast.ClassDef):
                        docs.append(self._doc_from_class(rel, node))
                        for item in node.body:
                            if isinstance(item, ast.FunctionDef) and not item.name.startswith("_"):
                                docs.append(self._doc_from_method(rel, node.name, item))
            except Exception:
                continue
        
        return docs

    def _doc_from_function(self, file: str, node: ast.FunctionDef) -> CodeDoc:
        args = []
        for arg in node.args.args:
            annotation = None
            if arg.annotation:
                annotation = ast.unparse(arg.annotation) if hasattr(ast, 'unparse') else str(arg.annotation)
            args.append({"name": arg.arg, "type": annotation})
        
        returns = None
        if node.returns:
            returns = ast.unparse(node.returns) if hasattr(ast, 'unparse') else str(node.returns)
        
        docstring = ast.get_docstring(node)
        
        return CodeDoc(
            file=file,
            type="function",
            name=node.name,
            signature=f"{node.name}({', '.join(a['name'] for a in args)})",
            docstring=docstring,
            parameters=args,
            returns=returns,
            examples=[],
        )

    def _doc_from_class(self, file: str, node: ast.ClassDef) -> CodeDoc:
        docstring = ast.get_docstring(node)
        methods = [n.name for n in node.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
        
        return CodeDoc(
            file=file,
            type="class",
            name=node.name,
            signature=f"class {node.name}",
            docstring=docstring,
            parameters=[{"name": m, "type": "method"} for m in methods],
            returns=None,
            examples=[],
        )

    def _doc_from_method(self, file: str, class_name: str, node: ast.FunctionDef) -> CodeDoc:
        args = []
        for arg in node.args.args:
            if arg.arg != "self":
                annotation = None
                if arg.annotation:
                    annotation = ast.unparse(arg.annotation) if hasattr(ast, 'unparse') else str(arg.annotation)
                args.append({"name": arg.arg, "type": annotation})
        
        returns = None
        if node.returns:
            returns = ast.unparse(node.returns) if hasattr(ast, 'unparse') else str(node.returns)
        
        docstring = ast.get_docstring(node)
        
        return CodeDoc(
            file=file,
            type="method",
            name=f"{class_name}.{node.name}",
            signature=f"{node.name}({', '.join(a['name'] for a in args)})",
            docstring=docstring,
            parameters=args,
            returns=returns,
            examples=[],
        )

    def _generate_overview(self, modules: list[dict], dependencies: dict) -> str:
        total_files = len(modules)
        total_classes = sum(len(m["classes"]) for m in modules)
        total_functions = sum(len(m["functions"]) for m in modules)
        
        return f"""# Project Overview

This project contains **{total_files} Python modules** with **{total_classes} classes** and **{total_functions} functions**.

## Key Statistics
- **Modules**: {total_files}
- **Classes**: {total_classes}
- **Functions**: {total_functions}
- **Dependencies**: {len(dependencies)} files detected

## Module Summary
{chr(10).join(f"- `{m['file']}`: {len(m['classes'])} classes, {len(m['functions'])} functions" for m in modules[:10])}
{'...' if len(modules) > 10 else ''}
"""

    def _generate_architecture(self, modules: list[dict]) -> str:
        # Group by directory
        dirs = {}
        for m in modules:
            dir_name = str(Path(m["file"]).parent)
            if dir_name == ".":
                dir_name = "root"
            if dir_name not in dirs:
                dirs[dir_name] = []
            dirs[dir_name].append(m)

        arch = "## Project Architecture\n\n"
        for dir_name, mods in sorted(dirs.items()):
            arch += f"### {dir_name}/\n"
            for m in mods:
                arch += f"- `{m['file']}`"
                if m["classes"]:
                    arch += f" → Classes: {', '.join(m['classes'])}"
                if m["functions"]:
                    arch += f" → Functions: {', '.join(m['functions'][:5])}"
                arch += "\n"
            arch += "\n"
        
        return arch

    def _generate_setup(self, dependencies: dict) -> str:
        setup = "## Setup & Installation\n\n"
        
        if "requirements.txt" in dependencies:
            setup += """### Python (pip)
```bash
pip install -r requirements.txt
```
"""
        if "pyproject.toml" in dependencies:
            setup += """### Python (Poetry)
```bash
poetry install
```
"""
        if "package.json" in dependencies:
            setup += """### Node.js
```bash
npm install
# or
pnpm install
# or
yarn install
```
"""
        if "go.mod" in dependencies:
            setup += """### Go
```bash
go mod download
```
"""
        if "Cargo.toml" in dependencies:
            setup += """### Rust
```bash
cargo build
```
"""
        
        setup += "\n### Environment Variables\n"
        env_example = self.project_path / ".env.example"
        if env_example.exists():
            setup += f"```bash\ncp .env.example .env\n# Edit .env with your values\n```\n"
        else:
            setup += "Create a `.env` file with required variables.\n"
        
        return setup

    def _generate_usage(self, api_docs: list[APIDoc], code_docs: list[CodeDoc]) -> str:
        usage = "## Usage\n\n"
        
        if api_docs:
            usage += "### API Endpoints\n\n"
            for api in api_docs[:20]:
                usage += f"- **{api.method} {api.path}** - {api.summary}\n"
            usage += "\n"
        
        if code_docs:
            usage += "### Key Functions & Classes\n\n"
            for doc in code_docs[:20]:
                if doc.type in {"function", "class"}:
                    usage += f"- **{doc.name}** ({doc.type}) - {doc.file}\n"
                    if doc.docstring:
                        usage += f"  {doc.docstring.split(chr(10))[0]}\n"
            usage += "\n"
        
        return usage

    def _to_markdown(self, docs: ProjectDocumentation) -> str:
        md = f"# Project Documentation\n\n"
        md += docs.overview + "\n"
        md += docs.architecture + "\n"
        md += docs.setup + "\n"
        md += docs.usage + "\n"
        
        if docs.api_docs:
            md += "## API Reference\n\n"
            for api in docs.api_docs:
                md += f"### {api.method} {api.path}\n"
                md += f"{api.description}\n\n"
                if api.parameters:
                    md += "**Parameters:**\n"
                    for p in api.parameters:
                        md += f"- `{p.get('name', '')}` ({p.get('type', 'any')}): {p.get('description', '')}\n"
                    md += "\n"
        
        if docs.code_docs:
            md += "## Code Reference\n\n"
            for doc in docs.code_docs:
                md += f"### `{doc.name}` ({doc.type})\n"
                md += f"**File:** `{doc.file}`\n\n"
                md += f"**Signature:** `{doc.signature}`\n\n"
                if doc.docstring:
                    md += f"{doc.docstring}\n\n"
                if doc.parameters:
                    md += "**Parameters:**\n"
                    for p in doc.parameters:
                        md += f"- `{p['name']}` ({p.get('type', 'any')})\n"
                    md += "\n"
                if doc.returns:
                    md += f"**Returns:** {doc.returns}\n\n"
        
        return md

    def _to_html(self, docs: ProjectDocumentation) -> str:
        md = self._to_markdown(docs)
        # Simple markdown to HTML conversion
        html = md.replace("# ", "<h1>").replace("\n# ", "</h1>\n<h1>")
        html = html.replace("## ", "<h2>").replace("\n## ", "</h2>\n<h2>")
        html = html.replace("### ", "<h3>").replace("\n### ", "</h3>\n<h3>")
        html = html.replace("**", "<strong>").replace("**", "</strong>")
        html = html.replace("`", "<code>").replace("`", "</code>")
        html = html.replace("\n\n", "</p><p>")
        html = f"<html><body><p>{html}</p></body></html>"
        return html

    async def ai_enhance_docs(self, docs: ProjectDocumentation) -> ProjectDocumentation:
        """Use AI to enhance documentation with better descriptions"""
        prompt = f"""Enhance this project documentation with better descriptions:

Project Overview:
{docs.overview}

Architecture:
{docs.architecture}

API Endpoints:
{json.dumps([{"path": a.path, "method": a.method, "summary": a.summary} for a in docs.api_docs])}

Key Code:
{json.dumps([{"name": c.name, "type": c.type, "signature": c.signature, "docstring": c.docstring} for c in docs.code_docs[:20]])}

Improve:
1. Overview - make it more descriptive
2. Architecture - explain module relationships
3. Add missing API parameter descriptions
4. Enhance code docstrings

Return JSON with enhanced fields."""

        messages = [
            LLMMessage(role="system", content="You are a technical writer. Improve documentation clarity and completeness. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.3)
            data = json.loads(response.content)
            
            docs.overview = data.get("overview", docs.overview)
            docs.architecture = data.get("architecture", docs.architecture)
            
            return docs
        except Exception:
            return docs

    def save(self, output_dir: str = "docs", format: str = "markdown") -> list[str]:
        if not self.project_path:
            return []
        
        out_path = Path(output_dir)
        out_path.mkdir(exist_ok=True)
        
        content = self.generate(format)
        main_file = out_path / f"DOCUMENTATION.{format}"
        main_file.write_text(content)
        
        # Generate individual files
        files = [str(main_file)]
        
        # API docs
        if self._analyze_project().api_docs:
            api_content = self._to_markdown(ProjectDocumentation(
                overview="", architecture="", setup="", usage="",
                api_docs=self._analyze_project().api_docs,
                code_docs=[], modules=[], dependencies={}
            ))
            api_file = out_path / "API.md"
            api_file.write_text(api_content)
            files.append(str(api_file))
        
        return files