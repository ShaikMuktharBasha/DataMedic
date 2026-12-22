"""Evaluate the default detector against the fixture's held-out label column."""
import json

from sklearn.metrics import precision_recall_fscore_support

from .data import infer, load_sample
from .ml import detect


def evaluate():
    df, labels = load_sample()
    schema = {name: infer(df[name], name) for name in df.columns}
    detection = detect(df, schema, sensitivity=5)
    result = {}
    for model, data in detection["models"].items():
        flagged = {r["id"] for r in data["rows"]}
        precision, recall, f1, _ = precision_recall_fscore_support(
            df.index.isin(labels), df.index.isin(flagged), average="binary", zero_division=0,
        )
        result[model] = {"precision": float(precision), "recall": float(recall), "f1": float(f1),
                         "true_positives": len(flagged & labels), "flagged": len(flagged)}
    return result


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
