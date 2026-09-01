"""
ingestion.py
------------
Category-aware ingestion for the 10 named PWI data sources. Each upload box
in the frontend maps to one CATEGORY key here. A category accepts a .csv or
.xlsx file; if the .xlsx has multiple sheets, each sheet becomes its own
table namespaced under the category so nothing collides across sources.

Also owns the real (non-gimmick) retention policy and audit logging.
"""

import os
import io
import json
import pandas as pd
from datetime import datetime, timezone

DATA_DIR = "data"
LOG_DIR = "logs"
AUDIT_LOG = os.path.join(LOG_DIR, "audit.log")

# Canonical category registry. `key` is the stable id the frontend sends,
# `label` is what a human reads, `critical` marks data that the retention
# policy must never purge regardless of age.
CATEGORIES = {
    "wri_integration":        {"label": "WRI Integration",              "critical": False},
    "water_risk_assessment":  {"label": "Water Risk Assessment",        "critical": False},
    "site_prioritization":    {"label": "Site Prioritization",          "critical": True},
    "baseline_and_targets":   {"label": "Baseline & Targets",           "critical": True},
    "implementation_tracker": {"label": "Implementation Tracker",       "critical": False},
    "self_assessment":        {"label": "Self Assessment",              "critical": False},
    "data_governance":        {"label": "Data Governance",              "critical": True},
    "pwi_dashboard":          {"label": "PWI Dashboard",                "critical": False},
    "cdp_report":             {"label": "CDP Report",                   "critical": True},
    "hydrobasins_pipeline":   {"label": "Hydris Basin Pipeline Data",   "critical": False},
}


def _audit(event: str, detail: dict):
    os.makedirs(LOG_DIR, exist_ok=True)
    record = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **detail}
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(record) + "\n")


def _safe_sheet_suffix(sheet_name: str) -> str:
    return sheet_name.strip().lower().replace(" ", "_").replace("/", "_")


def _detect_header_row(df_raw: pd.DataFrame, scan: int = 10) -> int:
    """
    Real-world workbooks open with banner titles, blank spacer rows, and
    section labels before the actual column header. Score the first rows and
    pick the most header-like one: many non-null, unique, mostly-text cells.
    """
    best_idx, best_score = 0, -1.0
    for i in range(min(scan, len(df_raw))):
        row = df_raw.iloc[i]
        cells = row.dropna()
        if len(cells) < 2:
            continue  # banner or spacer row
        texts = cells.astype(str)
        uniqueness = texts.nunique() / len(cells)
        textiness = (~texts.str.fullmatch(r"[\d.,%\s-]+")).mean()
        score = len(cells) * (1 + uniqueness + textiness)
        if score > best_score:
            best_idx, best_score = i, score
    return best_idx


def _frame_from_sheet(df_raw: pd.DataFrame) -> pd.DataFrame | None:
    """Rebuild a sheet as a clean table, or None if no tabular data exists."""
    df_raw = df_raw.dropna(how="all").dropna(axis=1, how="all")
    if df_raw.empty:
        return None

    header_idx = _detect_header_row(df_raw)
    header = df_raw.iloc[header_idx]
    df = df_raw.iloc[header_idx + 1:].copy()
    if df.empty:
        return None

    names, seen = [], {}
    for j, v in enumerate(header):
        name = " ".join(str(v).split()) if pd.notna(v) else f"column_{j + 1}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    df.columns = names

    df = df.dropna(how="all").dropna(axis=1, how="all")
    return df if not df.empty and len(df.columns) >= 2 else None


def ingest_category_file(category_key: str, filename: str, file_bytes: bytes) -> list[dict]:
    """
    Ingest an uploaded file for a given category. Returns a list of
    {table, rows, columns} dicts, one per table written (usually one, more
    if an .xlsx had multiple sheets).
    """
    if category_key not in CATEGORIES:
        raise ValueError(f"Unknown category '{category_key}'")

    os.makedirs(DATA_DIR, exist_ok=True)
    is_critical = CATEGORIES[category_key]["critical"]
    written = []

    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext in ("xlsx", "xls"):
        raw_sheets = pd.read_excel(io.BytesIO(file_bytes), sheet_name=None, header=None)
        sheets = {}
        for sheet_name, df_raw in raw_sheets.items():
            df = _frame_from_sheet(df_raw)
            if df is not None:
                sheets[sheet_name] = df
        if not sheets:
            raise ValueError("No tabular data found in any sheet of the workbook.")
    elif ext == "csv":
        sheets = {category_key: pd.read_csv(io.BytesIO(file_bytes))}
    else:
        raise ValueError(f"Unsupported file type '.{ext}'. Upload .csv or .xlsx.")

    for sheet_name, df in sheets.items():
        df = df.copy()
        df["ingested_at"] = datetime.now(timezone.utc).isoformat()
        df["is_critical"] = is_critical
        df["source_category"] = category_key

        if len(sheets) == 1:
            table_name = category_key
        else:
            table_name = f"{category_key}__{_safe_sheet_suffix(sheet_name)}"

        csv_path = os.path.join(DATA_DIR, f"{table_name}.csv")
        df.to_csv(csv_path, index=False)

        written.append({
            "table": f"{DATA_DIR}/{table_name}.csv",
            "rows": len(df),
            "columns": [c for c in df.columns if c not in ("ingested_at", "is_critical", "source_category")],
        })

        _audit("ingest", {
            "category": category_key,
            "source_file": filename,
            "table": f"{DATA_DIR}/{table_name}.csv",
            "rows": len(df),
            "critical": is_critical,
        })

    return written


def get_status() -> dict:
    """
    Returns per-category ingestion status for the upload page:
    which categories have data, row counts, last-ingested timestamp.
    """
    status = {}
    for key, meta in CATEGORIES.items():
        matches = []
        if os.path.isdir(DATA_DIR):
            matches = [f for f in os.listdir(DATA_DIR) if f.startswith(key) and f.endswith(".csv")]

        if not matches:
            status[key] = {"label": meta["label"], "critical": meta["critical"], "ingested": False}
            continue

        total_rows = 0
        last_ts = None
        for fname in matches:
            path = os.path.join(DATA_DIR, fname)
            try:
                df = pd.read_csv(path)
                total_rows += len(df)
                if "ingested_at" in df.columns and len(df):
                    ts = df["ingested_at"].iloc[-1]
                    if last_ts is None or ts > last_ts:
                        last_ts = ts
            except Exception:
                continue

        status[key] = {
            "label": meta["label"],
            "critical": meta["critical"],
            "ingested": True,
            "tables": len(matches),
            "rows": total_rows,
            "last_ingested_at": last_ts,
        }
    return status


def get_schema_catalog() -> dict:
    """Returns {file_path: [columns]} for every ingested CSV, across all categories."""
    catalog = {}
    if not os.path.isdir(DATA_DIR):
        return catalog
    for fname in sorted(os.listdir(DATA_DIR)):
        if fname.endswith(".csv"):
            path = os.path.join(DATA_DIR, fname)
            try:
                cols = [c for c in pd.read_csv(path, nrows=1).columns
                        if c not in ("ingested_at", "is_critical", "source_category")]
            except Exception:
                cols = []
            catalog[f"{DATA_DIR}/{fname}"] = cols
    return catalog


def get_globe_data() -> list[dict]:
    """
    Per-country site aggregates for the Living Water Globe. Scans ingested
    tables for one with a country column and a risk score column and returns
    [{country, sites, avg_risk, max_risk}].
    """
    if not os.path.isdir(DATA_DIR):
        return []

    best = None
    for fname in sorted(os.listdir(DATA_DIR)):
        if not fname.endswith(".csv"):
            continue
        try:
            df = pd.read_csv(os.path.join(DATA_DIR, fname))
        except Exception:
            continue
        country_col = next((c for c in df.columns if c.strip().lower() == "country"), None)
        risk_col = next((c for c in df.columns if "risk" in c.lower() and
                         pd.to_numeric(df[c], errors="coerce").notna().mean() > 0.5), None)
        if country_col and len(df) > (len(best[0]) if best else 0):
            best = (df, country_col, risk_col)

    if not best:
        return []

    df, country_col, risk_col = best
    df = df[df[country_col].notna() & (df[country_col].astype(str).str.lower() != "unknown")]
    out = []
    for country, group in df.groupby(country_col):
        rec = {"country": str(country), "sites": int(len(group))}
        if risk_col:
            risks = pd.to_numeric(group[risk_col], errors="coerce").dropna()
            if len(risks):
                rec["avg_risk"] = round(float(risks.mean()), 2)
                rec["max_risk"] = float(risks.max())
        out.append(rec)
    return sorted(out, key=lambda r: -r["sites"])


def apply_retention_policy(retention_days: int, dry_run: bool = True) -> dict:
    """Purges non-critical rows older than retention_days. Critical rows are never touched."""
    cutoff = datetime.now(timezone.utc).timestamp() - retention_days * 86400
    summary = {"files_scanned": 0, "rows_purged": 0, "dry_run": dry_run}

    if not os.path.isdir(DATA_DIR):
        return summary

    for fname in os.listdir(DATA_DIR):
        if not fname.endswith(".csv"):
            continue
        path = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(path)
        summary["files_scanned"] += 1

        if "ingested_at" not in df.columns or "is_critical" not in df.columns:
            continue

        ts = pd.to_datetime(df["ingested_at"], errors="coerce", utc=True)
        is_old = ts.astype("int64") // 10**9 < cutoff
        to_purge = is_old & (~df["is_critical"].astype(bool))

        purged_count = int(to_purge.sum())
        summary["rows_purged"] += purged_count

        if not dry_run and purged_count:
            df[~to_purge].to_csv(path, index=False)
            _audit("retention_purge", {
                "file": path, "rows_purged": purged_count, "retention_days": retention_days,
            })

    return summary


def read_audit_log(limit: int = 100) -> list[dict]:
    if not os.path.exists(AUDIT_LOG):
        return []
    with open(AUDIT_LOG) as f:
        lines = f.readlines()[-limit:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(out))


# ------------------------------------------------------------------
# Chat history — every exchange, kept as training data for the future
# Prediction Engine. Same append-only JSONL convention as the audit log.
# ------------------------------------------------------------------

CHAT_LOG = os.path.join(LOG_DIR, "chat_history.jsonl")


def log_chat_exchange(record: dict) -> None:
    """Append one chat exchange. Never raises -- logging must not break chat."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        entry = {"ts": datetime.now(timezone.utc).isoformat(), **record}
        with open(CHAT_LOG, "a") as f:
            f.write(json.dumps(entry, default=str) + "\n")
    except Exception:
        pass


def read_chat_history(limit: int = 200) -> list[dict]:
    if not os.path.exists(CHAT_LOG):
        return []
    with open(CHAT_LOG) as f:
        lines = f.readlines()[-limit:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(out))