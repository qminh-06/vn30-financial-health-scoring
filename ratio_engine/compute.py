"""Pure financial ratio calculations for non-bank company statements.

This module has no network, database, or file-system side effects. Bank-specific
ratios are implemented in :mod:`ratio_engine.banking`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class StatementInput:
    revenue: float
    net_profit: float
    total_assets: float
    total_liabilities: float
    total_equity: float
    current_assets: float
    current_liabilities: float
    cash_from_operations: float
    inventory: float = 0.0


def _divide(numerator: float, denominator: float, name: str) -> float:
    if denominator == 0:
        raise ZeroDivisionError(f"Cannot calculate {name}: denominator is zero")
    return numerator / denominator


def compute_all_ratios(statement: StatementInput) -> dict[str, float]:
    """Return the generic liquidity, leverage, profitability, and cash ratios."""
    return {
        "current_ratio": _divide(statement.current_assets, statement.current_liabilities, "current_ratio"),
        "quick_ratio": _divide(statement.current_assets - statement.inventory, statement.current_liabilities, "quick_ratio"),
        "debt_to_equity": _divide(statement.total_liabilities, statement.total_equity, "debt_to_equity"),
        "debt_to_asset": _divide(statement.total_liabilities, statement.total_assets, "debt_to_asset"),
        "roe": _divide(statement.net_profit, statement.total_equity, "roe"),
        "roa": _divide(statement.net_profit, statement.total_assets, "roa"),
        "net_profit_margin": _divide(statement.net_profit, statement.revenue, "net_profit_margin"),
        "asset_turnover": _divide(statement.revenue, statement.total_assets, "asset_turnover"),
        "cfo_to_net_income": _divide(statement.cash_from_operations, statement.net_profit, "cfo_to_net_income"),
    }
