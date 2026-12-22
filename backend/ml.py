import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from threadpoolctl import threadpool_limits

from .data import formatted


def detect(df, schema, sensitivity):
    features, deviations = [], {}
    for name, kind in schema.items():
        if name.lower() in {"id", "uuid"} or name.lower().endswith("_id"):
            continue
        if kind in {"Number", "Date"}:
            values = formatted(df[name], kind)
            if kind == "Date":
                values = pd.Series(values.astype("int64") / 1e9, index=df.index).where(values.notna())
            if values.nunique() < 2:
                continue
            scale = max(1.0, float(values.abs().max()))
            normalized = values / scale
            median = normalized.median()
            mad = (normalized - median).abs().median() * 1.4826
            spread = mad or normalized.std(ddof=0) or 1.0
            z = (normalized - median) / spread
            features.append(z.fillna(0).clip(-25, 25).to_numpy())
            deviations[name] = (z.fillna(0).abs(), z.map(lambda v: f"{v:+.1f} robust deviations from median" if pd.notna(v) else ""))
        else:
            values = df[name].astype("string").fillna("(missing)")
            if values.nunique() < 2 or values.nunique() > min(100, max(10, len(df) // 2)):
                continue
            frequency = values.map(values.value_counts(normalize=True)).astype(float)
            rarity = -np.log(frequency)
            features.append(rarity.to_numpy())
            deviations[name] = (rarity, frequency.map(lambda f: f"Value occurs in {f:.1%} of records"))
        missing = df[name].isna()
        if missing.any() and not missing.all():
            features.append(missing.to_numpy(dtype=float))
            deviations[f"{name} (missingness)"] = (
                missing.astype(float) * -np.log(missing.mean()),
                missing.map(lambda v: f"Missing in {missing.mean():.1%} of records" if v else ""),
            )
    result = {"models": {}, "overlap": 0, "points": [], "reason": None, "features": list(deviations)}
    if len(df) < 5 or not features:
        result["reason"] = "Detection needs at least five rows and one usable, nonconstant feature."
        return result
    X = np.column_stack(features)
    count = max(1, int(np.ceil(len(X) * sensitivity / 100)))
    with threadpool_limits(limits=1):
        iso = IsolationForest(random_state=42, n_estimators=100, n_jobs=1).fit(X)
        lof = LocalOutlierFactor(n_neighbors=min(20, len(X) - 1), n_jobs=1)
        lof.fit_predict(X)
        scores = {"isolation": -iso.score_samples(X), "lof": -lof.negative_outlier_factor_}
    flags = {}
    for model, raw in scores.items():
        # Exclude ties at the background score so identical rows are not flagged arbitrarily.
        order = np.argsort(-raw, kind="stable")[:count]
        indices = [int(i) for i in order if raw[i] > np.median(raw)]
        rows = []
        for i in indices:
            strongest = sorted(deviations.items(), key=lambda item: -item[1][0].iloc[i])[:3]
            rows.append({"id": int(df.index[i]), "score": round(float(raw[i]), 5),
                         "reasons": [{"feature": name, "detail": detail.iloc[i]}
                                     for name, (strength, detail) in strongest if strength.iloc[i] > 0]})
        flags[model] = set(indices)
        result["models"][model] = {"count": len(rows), "rows": rows}
    result["overlap"] = len(flags["isolation"] & flags["lof"])
    positions = sorted(set(np.linspace(0, len(df) - 1, min(len(df), 250), dtype=int)) | flags["isolation"] | flags["lof"])
    result["points"] = [{"id": int(df.index[i]), "isolation": round(float(scores["isolation"][i]), 5),
                         "lof": round(float(scores["lof"][i]), 5), "isolationFlag": i in flags["isolation"],
                         "lofFlag": i in flags["lof"]} for i in positions]
    return result
