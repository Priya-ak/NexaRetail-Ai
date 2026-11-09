"""Tiny dependency-free demand forecasting. A transparent baseline is always computed; the linear-trend model is only
preferred when it beats the baseline in a back-test on the same history (no accuracy is claimed otherwise)."""
from statistics import mean


def _ols(y: list[float]) -> tuple[float, float]:
    n = len(y)
    xs = list(range(n))
    mx, my = mean(xs), mean(y)
    den = sum((x - mx) ** 2 for x in xs) or 1.0
    slope = sum((x - mx) * (v - my) for x, v in zip(xs, y)) / den
    return slope, my - slope * mx


def _mae(actual, pred) -> float:
    return mean(abs(a - p) for a, p in zip(actual, pred)) if actual else 0.0


def forecast(series: list[float], horizon: int = 7, holdout: int = 7) -> dict:
    n = len(series)
    if n < 21 or sum(1 for v in series if v > 0) < 10:
        return {"status": "insufficient_data", "message": "Need at least 21 days of history with 10+ active days.", "forecast": []}
    train, test = series[:-holdout], series[-holdout:]
    base_pred = [mean(train[-7:])] * holdout
    slope, icpt = _ols(train)
    lin_pred = [max(0.0, icpt + slope * (len(train) + i)) for i in range(holdout)]
    base_mae, lin_mae = _mae(test, base_pred), _mae(test, lin_pred)
    use_linear = lin_mae < base_mae * 0.95  # require a clear win over the baseline
    if use_linear:
        slope, icpt = _ols(series)
        fc = [max(0.0, icpt + slope * (n + i)) for i in range(horizon)]
        model = "linear_trend"
    else:
        fc = [mean(series[-7:])] * horizon
        model = "moving_average_7d"
    return {"status": "ok", "model": model, "forecast": [round(v, 2) for v in fc],
            "backtest": {"holdout_days": holdout, "baseline_mae": round(base_mae, 2), "linear_mae": round(lin_mae, 2)},
            "note": "Model chosen by back-test MAE on the last 7 known days; it is an estimate, not a guarantee."}
