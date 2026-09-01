"""
engine.py
---------
Text-to-SQL orchestration: prompts the local LLM, validates the SQL through
sql_guard before executing anything, retries with the error fed back to the
model if the SQL is invalid or fails to run, then synthesizes a plain-English
answer from the result.
"""

import duckdb
import ollama
from sql_guard import validate_sql, SQLGuardError

MODEL = "qwen2.5-coder:7b"
MAX_ATTEMPTS = 3


def _build_system_prompt(schema_catalog: dict) -> str:
    schema_lines = "\n".join(
        f"- '{path}' columns: {', '.join(cols)}"
        for path, cols in schema_catalog.items()
    ) or "(no tables ingested yet)"

    return f"""You are the AI engine for Project Poseidon, a water stewardship
analytics platform. You generate DuckDB SQL to answer questions using ONLY
the tables listed below. Never invent table names or reference any file path
that is not listed here.

Available tables:
{schema_lines}

Rules:
1. Respond with a single SELECT statement only, wrapped in ```sql ``` fences.
2. No explanations outside the code block.
3. Reference tables exactly as shown above, e.g. FROM 'data/example.csv'.
4. Do not use read_csv, read_json, glob, or any file-reading function other
   than plain FROM 'data/....csv' references to the tables listed above.
5. Only SELECT statements: no INSERT/UPDATE/DELETE/ATTACH/COPY/PRAGMA/etc.
6. CRITICAL RULE FOR CSV DATA: Because data comes from CSVs, DuckDB often reads numeric columns as VARCHAR. Whenever you use math or aggregations like SUM(), AVG(), MIN(), or MAX(), you MUST explicitly cast the column to a DOUBLE.
   Example: Instead of SUM(withdrawal), use SUM(TRY_CAST(withdrawal AS DOUBLE)).
7. Use ILIKE instead of = for string comparisons to be case-insensitive.
8. QUOTING COLUMNS: If a column name contains spaces (like 'Overal Risk'), you MUST wrap it in double quotes (like "Overal Risk"). NEVER use backticks (`).
9. COMPARISONS: To compare two values of a column (e.g. India vs Vietnam),
   query ONE table and GROUP BY that column with a WHERE filter, e.g.
   SELECT country, AVG(TRY_CAST("Overal Risk" AS DOUBLE)) FROM '...' WHERE country ILIKE 'India' OR country ILIKE 'Vietnam' GROUP BY country.
   NEVER use UNION/UNION ALL across different tables. If you must UNION, every
   SELECT must have exactly the same number of columns.
10. TABLE CHOICE: Pick the single table whose COLUMN NAMES best match the
   question. Ignore tables whose columns are clearly unrelated.
11. SMALL TALK: ONLY for a bare greeting, thanks, or question about yourself
   (e.g. "hello", "hi", "thanks", "who are you", "what can you do") with NO
   analytical content, respond with EXACTLY:
   NO_QUERY_NEEDED: <a short, friendly reply as Poseidon, the water
   stewardship AI copilot>
   Any question naming a country, region, metric, or comparison (even if you
   are not sure the exact columns exist) is NOT small talk -- write SQL for
   it using your best judgment of the closest matching columns. Never use
   NO_QUERY_NEEDED to avoid a hard query.
"""


def _extract_sql(raw_content: str) -> str:
    if "```sql" in raw_content:
        sql = raw_content.split("```sql")[1].split("```")[0].strip()
    elif "```" in raw_content:
        sql = raw_content.split("```")[1].split("```")[0].strip()
    else:
        sql = raw_content.strip()

    # Programmatic Sanitization: Forcefully replace MySQL backticks with DuckDB double quotes
    return sql.replace("`", '"')


def ask_poseidon(chat_history: list, schema_catalog: dict):
    """
    Runs the self-correcting text-to-SQL loop with conversational memory.
    Returns (final_sql_or_None, result_df_or_None, message, attempt_log).
    """
    system_prompt = _build_system_prompt(schema_catalog)
    messages = [{"role": "system", "content": system_prompt}]

    # Append the conversation history to give the LLM memory
    for msg in chat_history:
        # Handle both Pydantic model objects and plain dicts
        role = getattr(msg, "role", None) or msg.get("role")
        content = getattr(msg, "content", None) or msg.get("content")
        messages.append({"role": role, "content": content})

    # Keep track of the user's latest query to contextualize the final answer
    user_prompt = messages[-1]["content"] if len(messages) > 1 else ""

    attempt_log = []

    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = ollama.chat(model=MODEL, messages=messages)
        raw_content = response["message"]["content"]

        if raw_content.strip().startswith("NO_QUERY_NEEDED:"):
            reply = raw_content.split("NO_QUERY_NEEDED:", 1)[1].strip()
            attempt_log.append({"attempt": attempt, "sql": None, "error": None})
            return None, None, reply, attempt_log

        candidate_sql = _extract_sql(raw_content)

        try:
            safe_sql = validate_sql(candidate_sql)
        except SQLGuardError as guard_err:
            attempt_log.append({"attempt": attempt, "sql": candidate_sql, "error": str(guard_err)})
            messages.append({"role": "assistant", "content": raw_content})
            messages.append({
                "role": "user",
                "content": (
                    f"That SQL was rejected: {guard_err}. "
                    f"Please produce a corrected single SELECT statement, "
                    f"following the rules exactly."
                ),
            })
            continue

        try:
            result_df = duckdb.query(safe_sql).to_df()
        except Exception as exec_err:
            attempt_log.append({"attempt": attempt, "sql": safe_sql, "error": str(exec_err)})
            messages.append({"role": "assistant", "content": raw_content})

            # Smart error recovery hints based on the type of failure
            error_hint = ""
            if "Set operations" in str(exec_err) or "UNION" in str(exec_err).upper():
                error_hint = (
                    "\nHint: Do NOT use UNION. Answer from ONE table: "
                    "SELECT <group_col>, <aggregates> FROM '<table>' "
                    "WHERE <group_col> ILIKE '<value1>' OR <group_col> ILIKE '<value2>' "
                    "GROUP BY <group_col>."
                )
            elif "VARCHAR" in str(exec_err) or "type casts" in str(exec_err):
                error_hint = (
                    "\nHint: DuckDB is failing because a column is text (VARCHAR). "
                    "You must wrap the column in TRY_CAST(column_name AS DOUBLE) "
                    "inside your SUM() or AVG()."
                )
            elif "Unexpected token" in str(exec_err) or "Invalid expression" in str(exec_err) or "SQL failed to parse" in str(exec_err):
                error_hint = (
                    "\nHint: Ensure you are using DOUBLE QUOTES (\") for column names "
                    "with spaces, and verify all GROUP BY or WHERE clauses are complete "
                    "without trailing words."
                )

            messages.append({
                "role": "user",
                "content": (
                    f"That SQL failed to execute against DuckDB with error: "
                    f"{exec_err}. {error_hint}\nPlease fix and return a corrected SELECT statement."
                ),
            })
            continue

        # Success — synthesize a plain-English summary and provide ESG mitigations.
        synthesis_prompt = (
            f"The user asked: '{user_prompt}'.\n"
            f"The query result (first rows) is:\n{result_df.head(20).to_string()}\n\n"
            f"1. First, write a concise, factual business summary of these findings.\n"
            f"2. Second, act as an expert Water Stewardship Copilot: provide actionable ESG "
            f"mitigations, strategic solutions, or next steps to address any risks, high "
            f"withdrawal volumes, or operational issues implied by this data.\n"
            f"Do not invent numbers not present in the data, but rely on your ESG expertise "
            f"to suggest best practices."
        )
        summary = ollama.chat(
            model=MODEL,
            messages=[{"role": "user", "content": synthesis_prompt}],
        )["message"]["content"]

        attempt_log.append({"attempt": attempt, "sql": safe_sql, "error": None})
        return safe_sql, result_df, summary, attempt_log

    # All attempts exhausted.
    last_error = attempt_log[-1]["error"] if attempt_log else "unknown error"
    return None, None, (
        f"I couldn't produce a safe, working query after {MAX_ATTEMPTS} attempts. "
        f"Last error: {last_error}"
    ), attempt_log