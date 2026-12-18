from __future__ import annotations

from typing import Any


def assign_pipeline_codes(rows: list[dict[str, Any]]) -> None:
    """Give each run a stable project serial from creation order.

    The same name can be used again. The serial is assigned before any
    list filter, so paging and search do not renumber a run.
    """
    ordered = sorted(
        rows,
        key=lambda row: (str(row.get("createdAt") or ""), str(row.get("id") or "")),
    )
    width = max(4, len(str(len(ordered))))
    for index, row in enumerate(ordered, start=1):
        row["pipelineCode"] = f"PL-{index:0{width}d}"
