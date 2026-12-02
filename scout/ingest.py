"""
Load a ticket export (ServiceNow / Jira / custom CSV) into one clean schema.
Anything that isn't in the file is filled with a safe default.
"""

import re

import pandas as pd

# canonical name -> accepted column names in real-world exports (lowercased)
ALIASES = {
    "ticket_id": ["ticket_id", "number", "incident_id", "incident", "id", "key"],
    "created_at": ["created_at", "opened_at", "created", "sys_created_on", "opened"],
    "priority": ["priority", "urgency"],
    "category": ["category", "type"],
    "sap_module": ["sap_module", "module", "subcategory"],
    "resolver_group": ["resolver_group", "assignment_group", "assigned_group", "team"],
    "short_description": ["short_description", "summary", "title", "subject"],
    "description": ["description", "details", "body"],
    "resolution_notes": ["resolution_notes", "close_notes", "resolution", "solution"],
    "hours_spent": ["hours_spent", "time_worked_hours", "effort_hours", "hours", "time_spent"],
}

TEXT_COLS = ["short_description", "description", "resolution_notes"]


def clean_text(text: str) -> str:
    """Strip instance-specific noise (IDs, partner names, job names) so tickets
    of the same *kind* look alike, while keeping SAP signal (tcodes, statuses)."""
    t = str(text)
    t = re.sub(r"\b[A-Z]+_[A-Z]{2}\b", " ", t)          # partner names like WALMART_US
    t = re.sub(r"\bZ[A-Z0-9_]{4,}\b", " zobject ", t)     # custom Z objects / jobs / programs
    t = t.lower()
    t = re.sub(r"\b\w*\d{4,}\w*\b", " ", t)               # long IDs, transports, doc numbers
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def load_tickets(path: str) -> pd.DataFrame:
    raw = pd.read_csv(path)
    lowered = {c.lower().strip(): c for c in raw.columns}

    out = pd.DataFrame(index=raw.index)
    for canon, names in ALIASES.items():
        src = next((lowered[n] for n in names if n in lowered), None)
        out[canon] = raw[src] if src else ""

    # keep ground-truth columns if present (synthetic data only)
    for c in raw.columns:
        if c.startswith("_true"):
            out[c] = raw[c]

    if "short_description" not in lowered and out["short_description"].eq("").all():
        raise ValueError("Could not find a ticket summary column (short_description / summary / title).")

    for c in TEXT_COLS:
        out[c] = out[c].fillna("").astype(str)
    out["hours_spent"] = pd.to_numeric(out["hours_spent"], errors="coerce").fillna(0.0)
    out["created_at"] = pd.to_datetime(out["created_at"], errors="coerce")

    out["text"] = (out["short_description"] + " . " + out["description"] + " . " + out["resolution_notes"])
    out["text_clean"] = out["text"].map(clean_text)

    out = out[out["text_clean"].str.len() > 0].reset_index(drop=True)
    return out