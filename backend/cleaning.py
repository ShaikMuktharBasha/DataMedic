from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from .data import TYPES, formatted


class Action(BaseModel):
    kind: Literal["impute", "convert", "deduplicate", "remove"]
    column: str | None = None
    target: str | None = None
    ids: list[int] = Field(default_factory=list, max_length=2000)


def clean(df, schema, actions, approved_ids):
    updated, types = df.copy(), schema.copy()
    for action in actions:
        if action.kind == "deduplicate":
            updated = updated.drop_duplicates()
        elif action.kind == "remove":
            if not action.ids or not set(action.ids) <= approved_ids:
                raise ValueError("Select flagged rows from the current detection run.")
            updated = updated.drop(index=action.ids, errors="ignore")
        else:
            name = action.column
            if name not in types:
                raise ValueError("Select a valid column.")
            if action.kind == "convert":
                if action.target not in TYPES:
                    raise ValueError("Select a valid target format.")
                types[name] = action.target
                values = formatted(updated[name], action.target)
                if action.target == "Date":
                    values = values.dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                updated[name] = values.astype(object).where(values.notna(), None)
            else:
                values = formatted(updated[name], types[name]).dropna()
                if values.empty:
                    raise ValueError(f"{name} has no valid values to use for imputation.")
                if types[name] == "Number":
                    scale = max(1.0, values.abs().max())
                    replacement = float((values / scale).median() * scale)
                elif types[name] == "Date":
                    replacement = values.mode().iloc[0].strftime("%Y-%m-%dT%H:%M:%SZ")
                else:
                    replacement = values.mode().iloc[0]
                updated[name] = updated[name].where(updated[name].notna(), replacement)
    if updated.empty:
        raise ValueError("Keep at least one record in the dataset.")
    return updated, types


def summarize_changes(before, after):
    removed = before.index.difference(after.index)
    common = before.loc[after.index]
    equal = common.eq(after).fillna(False) | (common.isna() & after.isna())
    positions = (~equal).to_numpy().nonzero()
    changes = []
    for i, j in zip(positions[0][:30], positions[1][:30]):
        old, new = common.iat[i, j], after.iat[i, j]
        changes.append({"id": int(after.index[i]), "column": str(after.columns[j]),
                        "before": None if pd.isna(old) else old, "after": None if pd.isna(new) else new})
    return {"removedCount": len(removed), "removedIds": removed[:30].tolist(),
            "changedCount": len(positions[0]), "changes": changes}
