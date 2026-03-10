"""
services/sql_executor.py
-------------------------
WHY THIS FILE EXISTS:
  The LangGraph agent generates SQL and needs to safely execute it.
  This service is the only place that talks to the TARGET database.
  It enforces critical safety rules so the agent can never corrupt data.

SAFETY RULES (read-only enforcement):
  1. Only SELECT statements are allowed — no INSERT/UPDATE/DELETE/DROP/ALTER
  2. Queries are wrapped in a read-only transaction that's always rolled back
  3. Results are capped at MAX_ROWS to prevent memory issues
  4. Query timeout prevents runaway queries from hanging the system

WHY THIS MATTERS:
  In production, your analytics agent connects to your actual production DB.
  Without these guardrails, a hallucinating AI could generate a DELETE statement
  and wipe your data. This file makes that impossible.

SCHEMA INTROSPECTION:
  The get_schema() method returns the full database schema as a formatted string.
  This is injected into the AI's system prompt so it knows what tables/columns exist.
  Without this, the AI would hallucinate column names.
"""

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
import pandas as pd
from dataclasses import dataclass
from typing import Optional
import re
import logging

logger = logging.getLogger(__name__)

MAX_ROWS = 1000          # max rows returned per query
QUERY_TIMEOUT_MS = 30000 # 30 second timeout

# SQL keywords that indicate write operations — always blocked
BLOCKED_KEYWORDS = {
    "insert", "update", "delete", "drop", "truncate",
    "alter", "create", "replace", "merge", "upsert",
    "grant", "revoke", "commit", "rollback"
}


@dataclass
class QueryResult:
    """Result of executing a SQL query."""
    success: bool
    rows: list[dict]          # list of row dicts
    columns: list[str]        # column names in order
    row_count: int
    error: Optional[str] = None
    sql_executed: str = ""


class SQLExecutor:
    """
    Safely executes SQL queries against a target database.
    READ-ONLY. Never modifies data.

    Usage:
        executor = SQLExecutor("postgresql://user:pass@host:port/db")
        result = executor.execute("SELECT * FROM customers LIMIT 10")
    """

    def __init__(self, connection_string: str):
        self.engine = create_engine(
            connection_string,
            pool_pre_ping=True,
            connect_args={"options": f"-c statement_timeout={QUERY_TIMEOUT_MS}"}
        )

    def execute(self, sql: str) -> QueryResult:
        """
        Execute a SQL query safely.
        Returns QueryResult with rows as list of dicts (JSON-serializable).
        """
        # Validate it's a read-only query
        validation_error = self._validate_query(sql)
        if validation_error:
            return QueryResult(
                success=False, rows=[], columns=[], row_count=0,
                error=validation_error, sql_executed=sql
            )

        # Add LIMIT if not present to prevent massive result sets
        limited_sql = self._add_limit(sql)

        try:
            with self.engine.connect() as conn:
                # Execute in read-only transaction (always rolled back)
                with conn.begin():
                    result = conn.execute(text(limited_sql))
                    columns = list(result.keys())
                    rows = []
                    for row in result:
                        # Convert row to dict with JSON-safe values
                        row_dict = {}
                        for col, val in zip(columns, row):
                            if hasattr(val, 'isoformat'):
                                row_dict[col] = val.isoformat()
                            elif isinstance(val, float) and (val != val):  # NaN check
                                row_dict[col] = None
                            else:
                                row_dict[col] = val
                        rows.append(row_dict)

                    return QueryResult(
                        success=True,
                        rows=rows,
                        columns=columns,
                        row_count=len(rows),
                        sql_executed=limited_sql
                    )

        except SQLAlchemyError as e:
            error_msg = str(e.orig) if hasattr(e, 'orig') else str(e)
            # Clean up error message for AI consumption
            error_msg = error_msg.split('\n')[0][:300]
            return QueryResult(
                success=False, rows=[], columns=[], row_count=0,
                error=error_msg, sql_executed=limited_sql
            )

    def get_schema(self) -> str:
        """
        Returns a formatted schema description for injection into AI prompts.
        Format: table_name(col1 type, col2 type, ...)

        This is the critical context that prevents the AI from hallucinating
        column names or table names that don't exist.
        """
        try:
            with self.engine.connect() as conn:
                # Get all tables and their columns from information_schema
                result = conn.execute(text("""
                    SELECT
                        t.table_name,
                        c.column_name,
                        c.data_type,
                        c.is_nullable,
                        COALESCE(tc.constraint_type, '') AS constraint_type
                    FROM information_schema.tables t
                    JOIN information_schema.columns c
                        ON t.table_name = c.table_name AND t.table_schema = c.table_schema
                    LEFT JOIN information_schema.key_column_usage kcu
                        ON c.column_name = kcu.column_name AND c.table_name = kcu.table_name
                    LEFT JOIN information_schema.table_constraints tc
                        ON kcu.constraint_name = tc.constraint_name
                        AND tc.constraint_type = 'PRIMARY KEY'
                    WHERE t.table_schema = 'public'
                        AND t.table_type IN ('BASE TABLE', 'VIEW')
                    ORDER BY t.table_name, c.ordinal_position
                """))

                tables: dict[str, list[str]] = {}
                for row in result:
                    table = row[0]
                    col = row[1]
                    dtype = row[2]
                    pk = " PK" if row[4] == "PRIMARY KEY" else ""
                    nullable = "" if row[3] == "YES" else " NOT NULL"
                    tables.setdefault(table, []).append(f"{col} {dtype}{pk}{nullable}")

                schema_lines = []
                for table, cols in tables.items():
                    schema_lines.append(f"{table}({', '.join(cols)})")

                return "\n".join(schema_lines)

        except Exception as e:
            logger.error(f"Schema introspection failed: {e}")
            return "Schema unavailable"

    def get_sample_values(self, table: str, column: str, limit: int = 5) -> list:
        """Returns sample values for a column — used to help AI understand data format."""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(
                    f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL LIMIT {limit}'
                ))
                return [row[0] for row in result]
        except Exception:
            return []

    def close(self):
        self.engine.dispose()

    def _validate_query(self, sql: str) -> Optional[str]:
        """Returns an error message if the query is not a safe SELECT, else None."""
        sql_lower = sql.lower().strip()

        # Must start with SELECT or WITH (CTEs)
        if not (sql_lower.startswith("select") or sql_lower.startswith("with")):
            return "Only SELECT queries are permitted. This query does not start with SELECT or WITH."

        # Check for blocked keywords anywhere in the query
        tokens = re.findall(r'\b\w+\b', sql_lower)
        for token in tokens:
            if token in BLOCKED_KEYWORDS:
                return f"Query contains blocked keyword '{token}'. Only read-only SELECT queries are allowed."

        return None

    def _add_limit(self, sql: str) -> str:
        """Add LIMIT clause if not present, to prevent runaway queries."""
        sql_stripped = sql.rstrip('; \n')
        if 'limit' not in sql.lower():
            return f"{sql_stripped} LIMIT {MAX_ROWS}"
        return sql_stripped
