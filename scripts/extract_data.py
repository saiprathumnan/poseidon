"""
Extract the real workspace data into clean local files POSEIDON can load fast.

Source of truth (read-only, never modified):
  ../../Hydris Hackathon/Hackathon Water Stewardship/Water Stewardship Module_Hydris_Nitin.xlsx
      -> sheet "Hydris Basin Sample Data" (648 sites)
  ../../Hydris Hackathon/PWI_Methodology_and_Calculation_Guide.docx
  ../../Hydris Hackathon/PWI_Explained.docx
  ../../Hydris Hackathon/Hydris_Build_Challenge_WQBA_Reference.docx

Outputs:
  data/sites.parquet         cleaned, numerically-typed 648-site dataset
  data/methodology_corpus/*.txt   plain-text chunks for the RAG index
"""

import re
from pathlib import Path

import pandas as pd
from docx import Document

ROOT = Path(__file__).resolve().parents[2]  # e:\hydris AI datacraft
HACKATHON = ROOT / "Hydris Hackathon"
OUT = Path(__file__).resolve().parents[1] / "data"
OUT.mkdir(exist_ok=True)

SITES_XLSX = HACKATHON / "Hackathon Water Stewardship" / "Water Stewardship Module_Hydris_Nitin.xlsx"
DOCS = {
    "pwi_methodology": HACKATHON / "PWI_Methodology_and_Calculation_Guide.docx",
    "pwi_explained": HACKATHON / "PWI_Explained.docx",
    "wqba_reference": HACKATHON / "Hydris_Build_Challenge_WQBA_Reference.docx",
}

# Empty / dead columns confirmed during workspace analysis - drop them explicitly
DEAD_COLUMNS = ["Physica lQuantity Overall", "Physical Quality Overall", "Reg And Rep Overall", "Notes"]

RISK_COLUMNS = [
    "Overal Risk",
    "Physical Scarcity",
    "Physical Flood",
    "riskPhysicalQuality",
    "Physical Overall",
    "Regulatory Overall",
    "Infrastructure Overall",
    "Reputational Overall",
    "Water Stress",
]


def extract_sites() -> pd.DataFrame:
    df = pd.read_excel(SITES_XLSX, sheet_name="Hydris Basin Sample Data")
    df = df.drop(columns=[c for c in DEAD_COLUMNS if c in df.columns], errors="ignore")
    df = df.drop(columns=[c for c in df.columns if str(c).startswith("Unnamed")], errors="ignore")

    for col in RISK_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.rename(columns={"Overal Risk": "Overall Risk"})

    # Parse "VN-Site-003 (Manufacturing)" -> site_code, industry
    pattern = re.compile(r"^(?P<code>[A-Za-z0-9\-]+)\s*\((?P<industry>[^)]+)\)\s*$")
    parsed = df["Site ID"].astype(str).str.extract(pattern)
    df["site_code"] = parsed["code"]
    df["industry"] = parsed["industry"]

    df = df.drop(columns=["Risk Source"], errors="ignore")
    return df


def extract_docx_text(path: Path) -> str:
    doc = Document(path)
    parts = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            parts.append(t)
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        chunks.append(text[start:end])
        start = end - overlap if end < len(text) else end
    return [c for c in chunks if c.strip()]


def main():
    print("Extracting Hydris Basin Sample Data ...")
    sites = extract_sites()
    sites.to_parquet(OUT / "sites.parquet", index=False)
    sites.to_csv(OUT / "sites.csv", index=False)
    print(f"  -> {len(sites)} sites, columns: {list(sites.columns)}")
    print(f"  -> saved to {OUT / 'sites.parquet'}")

    corpus_dir = OUT / "methodology_corpus"
    corpus_dir.mkdir(exist_ok=True)
    total_chunks = 0
    for name, path in DOCS.items():
        if not path.exists():
            print(f"  !! missing: {path}")
            continue
        text = extract_docx_text(path)
        chunks = chunk_text(text)
        for i, chunk in enumerate(chunks):
            (corpus_dir / f"{name}_{i:03d}.txt").write_text(chunk, encoding="utf-8")
        total_chunks += len(chunks)
        print(f"Extracted {name}: {len(text)} chars -> {len(chunks)} chunks")

    print(f"Done. {total_chunks} methodology chunks written to {corpus_dir}")


if __name__ == "__main__":
    main()
