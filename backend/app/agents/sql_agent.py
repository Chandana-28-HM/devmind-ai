import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TYPE_CHECKING

from app.ai.brain import brain
from app.ai.providers import LLMMessage
from app.database.connection import get_db, SessionLocal
from sqlalchemy import text, inspect

if TYPE_CHECKING:
    from app.agents.chat_agent import ChatAgent


@dataclass
class SQLResult:
    sql: str
    explanation: str
    columns: list[str]
    rows: list[dict]
    row_count: int
    execution_time_ms: float
    error: str | None = None


@dataclass
class TableInfo:
    name: str
    columns: list[dict]
    primary_keys: list[str]
    foreign_keys: list[dict]
    indexes: list[dict]
    row_count: int | None = None


class SQLAgent:
    def __init__(self, project_path: str | None = None):
        self.project_path = Path(project_path).resolve() if project_path else None
        self._schema_cache: dict[str, TableInfo] = {}
        self._db_initialized = False

    def _get_chat_agent_class(self):
        from app.agents.chat_agent import ChatAgent
        return ChatAgent

    def _init_db(self):
        if self._db_initialized:
            return
        try:
            db = SessionLocal()
            db.execute(text("SELECT 1"))
            db.close()
            self._db_initialized = True
        except Exception:
            self._db_initialized = False

    def get_schema(self, refresh: bool = False) -> dict[str, TableInfo]:
        if self._schema_cache and not refresh:
            return self._schema_cache

        self._init_db()
        if not self._db_initialized:
            return {}

        db = SessionLocal()
        try:
            inspector = inspect(db.bind)
            tables = inspector.get_table_names()

            for table_name in tables:
                columns = []
                for col in inspector.get_columns(table_name):
                    columns.append({
                        "name": col["name"],
                        "type": str(col["type"]),
                        "nullable": col["nullable"],
                        "default": str(col["default"]) if col["default"] else None,
                    })

                pk = inspector.get_pk_constraint(table_name)
                primary_keys = pk.get("constrained_columns", [])

                fks = []
                for fk in inspector.get_foreign_keys(table_name):
                    fks.append({
                        "columns": fk["constrained_columns"],
                        "referred_table": fk["referred_table"],
                        "referred_columns": fk["referred_columns"],
                    })

                indexes = []
                for idx in inspector.get_indexes(table_name):
                    indexes.append({
                        "name": idx["name"],
                        "columns": idx["column_names"],
                        "unique": idx["unique"],
                    })

                row_count = None
                try:
                    result = db.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
                    row_count = result.scalar()
                except Exception:
                    pass

                self._schema_cache[table_name] = TableInfo(
                    name=table_name,
                    columns=columns,
                    primary_keys=primary_keys,
                    foreign_keys=fks,
                    indexes=indexes,
                    row_count=row_count,
                )

            return self._schema_cache
        finally:
            db.close()

    def get_schema_summary(self) -> str:
        schema = self.get_schema()
        if not schema:
            return "No database connected or no tables found."

        summary = "Database Schema:\n"
        for table_name, info in schema.items():
            summary += f"\n📋 Table: {table_name}"
            if info.row_count:
                summary += f" ({info.row_count} rows)"
            summary += "\n"
            for col in info.columns:
                pk_marker = " 🔑" if col["name"] in info.primary_keys else ""
                summary += f"  - {col['name']}: {col['type']}{' NULL' if col['nullable'] else ' NOT NULL'}{pk_marker}\n"
            if info.foreign_keys:
                summary += "  Foreign Keys:\n"
                for fk in info.foreign_keys:
                    summary += f"    - {fk['columns']} -> {fk['referred_table']}.{fk['referred_columns']}\n"
        return summary

    async def natural_language_to_sql(
        self,
        question: str,
        use_ai: bool = True,
    ) -> SQLResult:
        import time
        start_time = time.time()

        if not self._db_initialized:
            self._init_db()

        if not self._db_initialized:
            return SQLResult(
                sql="",
                explanation="Database not configured",
                columns=[],
                rows=[],
                row_count=0,
                execution_time_ms=0,
                error="Database not configured. Check DB credentials in .env",
            )

        schema = self.get_schema()
        schema_summary = self.get_schema_summary()

        if use_ai:
            sql, explanation = await self._generate_sql_with_ai(question, schema_summary)
        else:
            sql, explanation = self._generate_sql_rule_based(question, schema)

        if not sql:
            return SQLResult(
                sql="",
                explanation="Could not generate SQL",
                columns=[],
                rows=[],
                row_count=0,
                execution_time_ms=(time.time() - start_time) * 1000,
                error="Failed to generate SQL",
            )

        db = SessionLocal()
        try:
            result = db.execute(text(sql))
            columns = list(result.keys()) if result.keys() else []
            rows = [dict(row._mapping) for row in result.fetchall()]
            row_count = len(rows)

            return SQLResult(
                sql=sql,
                explanation=explanation,
                columns=columns,
                rows=rows,
                row_count=row_count,
                execution_time_ms=(time.time() - start_time) * 1000,
            )
        except Exception as e:
            return SQLResult(
                sql=sql,
                explanation=explanation,
                columns=[],
                rows=[],
                row_count=0,
                execution_time_ms=(time.time() - start_time) * 1000,
                error=str(e),
            )
        finally:
            db.close()

    async def _generate_sql_with_ai(self, question: str, schema: str) -> tuple[str, str]:
        prompt = f"""Convert this natural language question to SQL:

Question: {question}

Database Schema:
{schema}

Rules:
1. Use only tables and columns defined in the schema
2. Use proper JOINs for related tables
3. Use appropriate WHERE clauses
4. Use LIMIT for large result sets (default 100)
5. Return valid PostgreSQL syntax
6. No DDL/DML (no CREATE, INSERT, UPDATE, DELETE, DROP)

Return JSON:
{{
  "sql": "SELECT ...",
  "explanation": "Explanation of what the query does"
}}"""

        messages = [
            LLMMessage(role="system", content="You are a SQL expert. Convert natural language to safe, efficient PostgreSQL queries. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.1)
            import json
            data = json.loads(response.content)
            return data.get("sql", ""), data.get("explanation", "")
        except Exception as e:
            return "", f"AI generation failed: {e}"

    def _generate_sql_rule_based(self, question: str, schema: dict) -> tuple[str, str]:
        question_lower = question.lower()

        if not schema:
            return "", "No schema available"

        if any(kw in question_lower for kw in ["all users", "list users", "show users"]):
            if "users" in schema:
                return "SELECT * FROM users LIMIT 100", "List all users"

        if any(kw in question_lower for kw in ["all projects", "list projects", "show projects"]):
            if "projects" in schema:
                return "SELECT * FROM projects LIMIT 100", "List all projects"

        if "count" in question_lower and "user" in question_lower:
            if "users" in schema:
                return "SELECT COUNT(*) as user_count FROM users", "Count total users"

        if "count" in question_lower and "project" in question_lower:
            if "projects" in schema:
                return "SELECT COUNT(*) as project_count FROM projects", "Count total projects"

        if "recent" in question_lower and "project" in question_lower:
            if "projects" in schema:
                return "SELECT * FROM projects ORDER BY created_at DESC LIMIT 10", "Show 10 most recent projects"

        return "", "Pattern not recognized. Use AI mode for complex queries."

    async def explain_sql(self, sql: str) -> str:
        prompt = f"""Explain this SQL query in simple terms:

```sql
{sql}
```

Provide:
1. What the query does
2. Which tables it uses
3. Any joins or filters
4. Expected result"""

        messages = [
            LLMMessage(role="system", content="You are a SQL educator. Explain queries clearly."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.3)
            return response.content
        except Exception:
            return "Could not generate explanation."

    def validate_sql(self, sql: str) -> tuple[bool, str | None]:
        sql_upper = sql.upper().strip()

        forbidden = [
            "INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER",
            "TRUNCATE", "GRANT", "REVOKE", "COMMIT", "ROLLBACK",
        ]

        for word in forbidden:
            if re.search(rf"\b{word}\b", sql_upper):
                return False, f"Forbidden keyword: {word}"

        if not sql_upper.startswith("SELECT"):
            return False, "Only SELECT queries allowed"

        return True, None

    def get_sample_data(self, table_name: str, limit: int = 5) -> list[dict]:
        self._init_db()
        if not self._db_initialized:
            return []

        db = SessionLocal()
        try:
            result = db.execute(text(f"SELECT * FROM {table_name} LIMIT {limit}"))
            return [dict(row._mapping) for row in result.fetchall()]
        except Exception:
            return []
        finally:
            db.close()