"""
services/chart_recommender.py
------------------------------
WHY THIS FILE EXISTS:
  After the agent executes a SQL query, it needs to decide what chart to show.
  A good chart choice depends on:
    1. The shape of the data (time series? categories? single number?)
    2. What the user asked (trend? comparison? breakdown?)
    3. How many rows/columns came back

  This service uses heuristics first (fast, deterministic), then Claude if ambiguous.
  The chart config it produces is consumed directly by Recharts in the React frontend.

CHART TYPE DECISION LOGIC:
  - 1 row, 1 column → "metric" (big number card)
  - date/month column + numeric → "line" (time series trend)
  - 2 columns (category + number) → "bar" (comparison)
  - 3+ columns with category + multiple numerics → "grouped_bar"
  - percentage/proportion data → "pie" (but only for ≤8 categories)

OUTPUT FORMAT:
  {
    "type": "line" | "bar" | "grouped_bar" | "pie" | "metric" | "table",
    "x_col": "month",           # column for x-axis (or label)
    "y_col": "total_mrr",       # column for y-axis (or value)
    "y_cols": ["col1", "col2"], # for grouped charts
    "title": "Monthly Revenue Trend",
    "x_label": "Month",
    "y_label": "MRR ($)",
    "description": "Why this chart was chosen"
  }
"""

from services.sql_executor import QueryResult
import re
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# Column name patterns that suggest time series
DATE_PATTERNS = {"date", "month", "week", "year", "day", "quarter", "period", "time", "at"}
# Patterns suggesting percentage/proportion
PERCENT_PATTERNS = {"rate", "pct", "percent", "ratio", "share"}
# Patterns suggesting monetary values
MONEY_PATTERNS = {"mrr", "arr", "revenue", "amount", "price", "value", "cost", "ltv", "sales"}


def recommend_chart(result: QueryResult, question: str = "") -> dict:
    """
    Recommends the best chart type for a query result.
    Returns a chart config dict ready for the React/Recharts frontend.
    """
    if not result.success or not result.rows:
        return {"type": "table", "title": "Query Results", "description": "No data to visualize"}

    cols = result.columns
    rows = result.rows
    num_rows = len(rows)
    num_cols = len(cols)

    # Classify columns
    numeric_cols = _get_numeric_cols(rows, cols)
    date_cols = _get_date_cols(cols)
    text_cols = [c for c in cols if c not in numeric_cols and c not in date_cols]

    # Single metric
    if num_rows == 1 and num_cols == 1:
        return {
            "type": "metric",
            "value_col": cols[0],
            "title": _make_title(question, cols[0]),
            "description": "Single aggregate value"
        }

    # Time series: has a date column + at least one numeric
    if date_cols and numeric_cols:
        time_col = date_cols[0]
        value_cols = numeric_cols

        if len(value_cols) == 1:
            return {
                "type": "line",
                "x_col": time_col,
                "y_col": value_cols[0],
                "title": _make_title(question, value_cols[0]),
                "x_label": _humanize(time_col),
                "y_label": _humanize(value_cols[0]),
                "description": f"Time series of {_humanize(value_cols[0])} over {_humanize(time_col)}"
            }
        else:
            # Multiple metrics over time → multi-line chart
            return {
                "type": "multi_line",
                "x_col": time_col,
                "y_cols": value_cols[:4],  # cap at 4 lines
                "title": _make_title(question, "Trends"),
                "x_label": _humanize(time_col),
                "description": f"Multiple metrics over time"
            }

    # Category + single numeric → bar chart
    if text_cols and len(numeric_cols) == 1:
        cat_col = text_cols[0]
        val_col = numeric_cols[0]

        # Pie chart for small categoricals that suggest proportions
        is_percent = any(p in val_col.lower() for p in PERCENT_PATTERNS)
        if num_rows <= 8 and is_percent:
            return {
                "type": "pie",
                "name_col": cat_col,
                "value_col": val_col,
                "title": _make_title(question, val_col),
                "description": f"Proportional breakdown by {_humanize(cat_col)}"
            }

        return {
            "type": "bar",
            "x_col": cat_col,
            "y_col": val_col,
            "title": _make_title(question, val_col),
            "x_label": _humanize(cat_col),
            "y_label": _humanize(val_col),
            "description": f"{_humanize(val_col)} by {_humanize(cat_col)}"
        }

    # Category + multiple numerics → grouped bar
    if text_cols and len(numeric_cols) > 1:
        return {
            "type": "grouped_bar",
            "x_col": text_cols[0],
            "y_cols": numeric_cols[:3],
            "title": _make_title(question, "Comparison"),
            "x_label": _humanize(text_cols[0]),
            "description": f"Grouped comparison by {_humanize(text_cols[0])}"
        }

    # Fallback to table
    return {
        "type": "table",
        "title": _make_title(question, "Results"),
        "description": "Raw query results"
    }


def _get_numeric_cols(rows: list[dict], cols: list[str]) -> list[str]:
    """Identifies numeric columns by checking actual values."""
    numeric = []
    for col in cols:
        sample_vals = [r[col] for r in rows[:10] if r.get(col) is not None]
        if sample_vals and all(isinstance(v, (int, float)) for v in sample_vals):
            numeric.append(col)
    return numeric


def _get_date_cols(cols: list[str]) -> list[str]:
    """Identifies date/time columns by name patterns."""
    return [c for c in cols if any(p in c.lower() for p in DATE_PATTERNS)]


def _humanize(col_name: str) -> str:
    """Converts snake_case to Title Case. 'total_mrr' → 'Total MRR'"""
    # Special case: known acronyms should stay uppercase
    acronyms = {"mrr", "arr", "ltv", "id", "api", "saas"}
    parts = col_name.split("_")
    return " ".join(
        part.upper() if part.lower() in acronyms else part.capitalize()
        for part in parts
    )


def _make_title(question: str, fallback: str) -> str:
    """Makes a chart title from the user's question, or falls back to column name."""
    if not question:
        return _humanize(fallback)
    # Trim question to a reasonable title length
    q = question.strip().rstrip("?")
    if len(q) <= 60:
        return q
    return q[:57] + "..."
