"""Generate the committed, labeled retail fixture with a fixed seed."""
from pathlib import Path

import numpy as np
import pandas as pd


def generate():
    rng = np.random.default_rng(42)
    n = 360
    df = pd.DataFrame({
        "order_id": [f"ORD-{10401+i}" for i in range(n)],
        "order_date": pd.Timestamp("2025-05-01") + pd.to_timedelta(rng.integers(0, 31, n), unit="D"),
        "region": rng.choice(["North", "South", "East", "West"], n),
        "category": rng.choice(["Accessories", "Apparel", "Electronics", "Home"], n),
        "order_value": np.round(rng.normal(148, 35, n).clip(28), 2),
        "quantity": rng.integers(1, 9, n),
        "discount": np.round(rng.beta(2, 8, n) * 0.6, 3),
        "customer_tenure": rng.integers(1, 48, n),
    })
    df["injected_anomaly"] = 0
    anomalies = rng.choice(n, 15, replace=False)
    for idx, i in enumerate(anomalies):
        df.loc[i, ["order_value", "quantity", "discount", "customer_tenure", "injected_anomaly"]] = [
            1300 + idx * 180, 50 + idx * 4, .76 + idx * .013, 130 + idx * 9, 1
        ]
    ordinary = np.setdiff1d(np.arange(n), anomalies)
    df.loc[rng.choice(ordinary, 44, replace=False), "discount"] = np.nan
    df.loc[rng.choice(ordinary, 32, replace=False), "category"] = None
    df["order_date"] = df["order_date"].dt.strftime("%Y-%m-%d")
    df.loc[rng.choice(ordinary, 12, replace=False), "order_date"] = "invalid-date"
    df = pd.concat([df, df.loc[ordinary[:16]]], ignore_index=True)
    df.to_csv(Path(__file__).with_name("sample.csv"), index=False)


if __name__ == "__main__":
    generate()
