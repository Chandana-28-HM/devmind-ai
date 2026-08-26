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
class TestCase:
    name: str
    code: str
    type: str  # unit, integration, api, edge


class TestAgent:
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

    def detect_framework(self, file_path: str, content: str) -> str:
        content_lower = content.lower()

        if "pytest" in content_lower or "import pytest" in content_lower:
            return "pytest"
        if "jest" in content_lower or "describe(" in content_lower or "it(" in content_lower:
            return "jest"
        if "vitest" in content_lower:
            return "vitest"
        if "unittest" in content_lower or "import unittest" in content_lower:
            return "unittest"
        if "testing" in content_lower and "go" in Path(file_path).suffix:
            return "go_test"

        suffix = Path(file_path).suffix
        if suffix == ".py":
            return "pytest"
        if suffix in [".js", ".ts", ".jsx", ".tsx"]:
            return "jest"
        if suffix == ".go":
            return "go_test"
        if suffix == ".java":
            return "junit"

        return "pytest"

    def extract_functions(self, content: str, file_path: str) -> list[dict[str, Any]]:
        functions = []
        suffix = Path(file_path).suffix

        if suffix == ".py":
            pattern = r"(?:^|\n)(?:async\s+)?def\s+(\w+)\s*\([^)]*\)\s*(?:->\s*\w+)?\s*:"
            for match in re.finditer(pattern, content):
                func_name = match.group(1)
                start = match.start()
                line_num = content[:start].count("\n") + 1
                functions.append({"name": func_name, "line": line_num, "is_async": "async" in match.group(0)})

        elif suffix in [".js", ".ts", ".jsx", ".tsx"]:
            patterns = [
                r"(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(",
                r"(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\([^)]*\)\s*=>",
                r"(?:async\s+)?(\w+)\s*\([^)]*\)\s*\{",
            ]
            for pattern in patterns:
                for match in re.finditer(pattern, content):
                    func_name = match.group(1)
                    if not func_name.startswith("_"):
                        start = match.start()
                        line_num = content[:start].count("\n") + 1
                        functions.append({"name": func_name, "line": line_num, "is_async": "async" in match.group(0)})

        return functions

    def extract_classes(self, content: str, file_path: str) -> list[dict[str, Any]]:
        classes = []
        suffix = Path(file_path).suffix

        if suffix == ".py":
            pattern = r"(?:^|\n)class\s+(\w+)\s*(?:\([^)]*\))?\s*:"
            for match in re.finditer(pattern, content):
                class_name = match.group(1)
                start = match.start()
                line_num = content[:start].count("\n") + 1
                classes.append({"name": class_name, "line": line_num})

        elif suffix in [".js", ".ts", ".jsx", ".tsx"]:
            pattern = r"(?:export\s+)?class\s+(\w+)"
            for match in re.finditer(pattern, content):
                class_name = match.group(1)
                start = match.start()
                line_num = content[:start].count("\n") + 1
                classes.append({"name": class_name, "line": line_num})

        return classes

    def generate_tests(
        self,
        file_path: str,
        test_type: str = "unit",
        framework: str | None = None,
    ) -> list[TestCase]:
        if not self.chat_agent or not self.chat_agent.project_context:
            return []

        content = self.chat_agent.project_context.get_file(file_path)
        if not content:
            return []

        framework = framework or self.detect_framework(file_path, content)
        functions = self.extract_functions(content, file_path)
        classes = self.extract_classes(content, file_path)

        tests = []

        if framework == "pytest":
            tests.extend(self._generate_pytest(file_path, content, functions, classes, test_type))
        elif framework in ["jest", "vitest"]:
            tests.extend(self._generate_jest(file_path, content, functions, classes, test_type))

        return tests

    def _generate_pytest(
        self,
        file_path: str,
        content: str,
        functions: list[dict],
        classes: list[dict],
        test_type: str,
    ) -> list[TestCase]:
        tests = []
        module_name = Path(file_path).stem
        test_file = f"tests/test_{module_name}.py"

        imports = "import pytest\n"
        if functions:
            first_func = functions[0]
            if first_func.get("is_async"):
                imports += "import asyncio\n"
        imports += f"\nfrom {file_path.replace('/', '.').replace('\\', '.').replace('.py', '')} import "

        items_to_import = []
        for f in functions:
            items_to_import.append(f["name"])
        for c in classes:
            items_to_import.append(c["name"])

        imports += ", ".join(items_to_import) + "\n\n"

        test_content = imports

        for func in functions:
            if func["name"].startswith("_"):
                continue

            test_name = f"test_{func['name']}"
            if func.get("is_async"):
                test_content += f"@pytest.mark.asyncio\nasync def {test_name}():\n"
                test_content += f"    # TODO: Implement test for {func['name']}\n"
                test_content += f"    result = await {func['name']}()\n"
                test_content += f"    assert result is not None\n\n"
            else:
                test_content += f"def {test_name}():\n"
                test_content += f"    # TODO: Implement test for {func['name']}\n"
                test_content += f"    result = {func['name']}()\n"
                test_content += f"    assert result is not None\n\n"

        for cls in classes:
            test_content += f"class Test{cls['name']}:\n"
            test_content += f"    def setup_method(self):\n"
            test_content += f"        self.instance = {cls['name']}()\n\n"

            for func in functions:
                if not func["name"].startswith("_"):
                    test_name = f"test_{func['name']}"
                    if func.get("is_async"):
                        test_content += f"    @pytest.mark.asyncio\n"
                        test_content += f"    async def {test_name}(self):\n"
                        test_content += f"        result = await self.instance.{func['name']}()\n"
                    else:
                        test_content += f"    def {test_name}(self):\n"
                        test_content += f"        result = self.instance.{func['name']}()\n"
                    test_content += f"        assert result is not None\n\n"

        if test_type == "edge":
            test_content += self._generate_edge_cases_pytest(functions, classes)

        return [TestCase(name=test_file, code=test_content, type=test_type)]

    def _generate_jest(
        self,
        file_path: str,
        content: str,
        functions: list[dict],
        classes: list[dict],
        test_type: str,
    ) -> list[TestCase]:
        tests = []
        module_name = Path(file_path).stem
        test_file = f"{module_name}.test.ts"

        imports = f"import {{ "
        items = [f["name"] for f in functions] + [c["name"] for c in classes]
        imports += ", ".join(items)
        imports += f" }} from './{module_name}';\n\n"

        test_content = imports

        for func in functions:
            if func["name"].startswith("_"):
                continue

            test_name = func["name"]
            if func.get("is_async"):
                test_content += f"describe('{test_name}', () => {{\n"
                test_content += f"  it('should work correctly', async () => {{\n"
                test_content += f"    const result = await {test_name}();\n"
                test_content += f"    expect(result).toBeDefined();\n"
                test_content += f"  }});\n"
                test_content += f"}});\n\n"
            else:
                test_content += f"describe('{test_name}', () => {{\n"
                test_content += f"  it('should work correctly', () => {{\n"
                test_content += f"    const result = {test_name}();\n"
                test_content += f"    expect(result).toBeDefined();\n"
                test_content += f"  }});\n"
                test_content += f"}});\n\n"

        for cls in classes:
            test_content += f"describe('{cls['name']}', () => {{\n"
            test_content += f"  let instance: {cls['name']};\n\n"
            test_content += f"  beforeEach(() => {{\n"
            test_content += f"    instance = new {cls['name']}();\n"
            test_content += f"  }});\n\n"

            for func in functions:
                if not func["name"].startswith("_"):
                    test_name = func["name"]
                    if func.get("is_async"):
                        test_content += f"  it('{test_name} should work', async () => {{\n"
                        test_content += f"    const result = await instance.{test_name}();\n"
                    else:
                        test_content += f"  it('{test_name} should work', () => {{\n"
                        test_content += f"    const result = instance.{test_name}();\n"
                    test_content += f"    expect(result).toBeDefined();\n"
                    test_content += f"  }});\n\n"

            test_content += f"}});\n\n"

        return [TestCase(name=test_file, code=test_content, type=test_type)]

    def _generate_edge_cases_pytest(self, functions: list, classes: list) -> str:
        edge = "\n# Edge case tests\n"
        for func in functions:
            if not func["name"].startswith("_"):
                edge += f"\ndef test_{func['name']}_empty_input():\n"
                edge += f"    # Test with empty/None input\n"
                edge += f"    pass\n\n"
                edge += f"def test_{func['name']}_invalid_input():\n"
                edge += f"    # Test with invalid input\n"
                edge += f"    pass\n\n"
        return edge

    async def ai_generate_tests(
        self,
        file_path: str,
        test_type: str = "unit",
        framework: str | None = None,
    ) -> list[TestCase]:
        if not self.chat_agent or not self.chat_agent.project_context:
            return []

        content = self.chat_agent.project_context.get_file(file_path)
        if not content:
            return []

        framework = framework or self.detect_framework(file_path, content)

        prompt = f"""Generate comprehensive {test_type} tests for this file:

File: {file_path}
Framework: {framework}
Test type: {test_type}

```{Path(file_path).suffix[1:] or 'text'}
{content}
```

Generate:
1. Unit tests for each function/method
2. Edge cases (empty, null, invalid inputs)
3. Error handling tests
4. Integration tests if applicable

Return as JSON array:
[{{"name": "test_file.py", "code": "full test file content", "type": "unit"}}]"""

        messages = [
            LLMMessage(role="system", content="You are a test engineer. Generate thorough, runnable tests. Return valid JSON only."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.3)
            import json
            tests_data = json.loads(response.content)

            return [
                TestCase(
                    name=t.get("name", f"test_{Path(file_path).stem}.py"),
                    code=t.get("code", ""),
                    type=t.get("type", test_type),
                )
                for t in tests_data
            ]
        except Exception as e:
            return [TestCase(name="error", code=f"Failed: {e}", type="error")]

    def run_tests(self, test_path: str | None = None) -> dict[str, Any]:
        import subprocess

        if test_path:
            cmd = ["python", "-m", "pytest", test_path, "-v", "--tb=short"]
        else:
            cmd = ["python", "-m", "pytest", "-v", "--tb=short"]

        try:
            result = subprocess.run(
                cmd,
                cwd=self.project_path,
                capture_output=True,
                text=True,
                timeout=120,
            )
            return {
                "success": result.returncode == 0,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "Tests timed out"}
        except Exception as e:
            return {"success": False, "error": str(e)}