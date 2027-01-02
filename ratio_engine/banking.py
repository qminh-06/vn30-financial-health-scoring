"""Pure quarterly ratio calculations for bank financial statements."""

import math

EARNING_ASSET_ITEMS = (
    "placements_with_and_loans_to_other_credit_institutions",
    "loans_and_advances_to_customers",
    "trading_securities",
    "investment_securities",
)
NIM_ASSET_ITEMS = (
    "balances_with_the_sbv",
    "placements_with_and_loans_to_other_credit_institutions",
    "loans_and_advances_to_customers",
    "trading_securities",
    "investment_securities",
)
ITEM_ID_ALIASES = {
    "total_assets": ("total_assets", "BS_TOTAL_ASSETS"),
    "owners_equity": ("owners_equity", "BS_OWNERS_EQUITY"),
    "deposits_from_customers": ("deposits_from_customers", "BS_CUSTOMER_DEPOSITS"),
    "loans_and_advances_to_customers": ("loans_and_advances_to_customers", "BS_LOANS_TO_CUSTOMERS"),
    "net_profit_loss_after_tax": ("net_profit_loss_after_tax", "IS_NET_PROFIT_AFTER_TAX"),
    "net_interest_income": ("net_interest_income", "IS_NET_INTEREST_INCOME"),
    "interest_and_similar_income": ("interest_and_similar_income", "IS_INTEREST_AND_SIMILAR_INCOME"),
    "interest_and_similar_expenses": ("interest_and_similar_expenses", "IS_INTEREST_AND_SIMILAR_EXPENSES"),
    "total_operating_income": ("total_operating_income", "IS_TOTAL_OPERATING_INCOME"),
    "general_and_admin_expenses": ("general_and_admin_expenses", "IS_GENERAL_AND_ADMIN_EXPENSES"),
    "balances_with_the_sbv": ("balances_with_the_sbv", "BS_BALANCES_WITH_STATE_BANK"),
    "placements_with_and_loans_to_other_credit_institutions": (
        "placements_with_and_loans_to_other_credit_institutions",
        "BS_DEPOSITS_AND_LOANS_TO_OTHER_CREDIT_INSTITUTIONS",
    ),
    "trading_securities": ("trading_securities", "BS_TRADING_SECURITIES"),
    "investment_securities": ("investment_securities", "BS_INVESTMENT_SECURITIES"),
    "accrued_interest_and_fee_receivables": (
        "accrued_interest_and_fee_receivables",
        "BS_INTEREST_AND_FEE_RECEIVABLES",
    ),
    "due_to_gov_and_loans_from_sbv": ("due_to_gov_and_loans_from_sbv", "BS_BORROWINGS_FROM_STATE_BANK"),
    "deposits_and_loans_from_other_credit_institutions": (
        "deposits_and_loans_from_other_credit_institutions",
        "BS_DEPOSITS_AND_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS",
    ),
    "convertible_bonds_cds_and_other_valuable_papers_issued": (
        "convertible_bonds_cds_and_other_valuable_papers_issued",
        "BS_ISSUED_VALUABLE_PAPERS",
    ),
}


def _value(frame, item_id: str, period: str) -> float | None:
    if frame is None:
        return None
    code_column = next((name for name in ("item_id", "id") if name in frame.columns), None)
    if code_column is None:
        return None
    aliases = ITEM_ID_ALIASES.get(item_id, (item_id,))

    if "report_period" in frame.columns or "period" in frame.columns:
        period_column = "report_period" if "report_period" in frame.columns else "period"
        value_column = next((name for name in ("item_value", "value") if name in frame.columns), None)
        if value_column is None:
            return None
        selected = frame.loc[
            frame[code_column].isin(aliases) & (frame[period_column].astype(str) == str(period)),
            value_column,
        ]
        if selected.empty:
            return None
        value = selected.iloc[0]
    elif period in frame.columns:
        selected = frame.loc[frame[code_column].isin(aliases), period]
        if selected.empty:
            return None
        value = selected.iloc[0]
    else:
        return None

    try:
        numeric_value = float(value)
        return None if math.isnan(numeric_value) else numeric_value
    except (TypeError, ValueError):
        return None


def _sum_values(frame, items: tuple[str, ...], period: str) -> float | None:
    values = [_value(frame, item, period) for item in items]
    if not values or any(value is None for value in values):
        return None
    return sum(values)


def _percent(
    numerator: float | None,
    denominator: float | None,
    multiplier: float = 1.0,
) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator * multiplier / denominator * 100


def compute_bank_ratios(balance_sheet, income_statement, period: str, previous_period: str | None = None) -> dict[str, float | None]:
    """Calculate ratios for one period from vnstock-style ``item_id`` frames.

    Financial statements may be cumulative year-to-date. Profit and interest
    measures are annualized using the quarter count implied by ``period``.
    Average balance sheet denominators use the prior period when supplied.
    """
    assets = _value(balance_sheet, "total_assets", period)
    equity = _value(balance_sheet, "owners_equity", period)
    deposits = _value(balance_sheet, "deposits_from_customers", period)
    loans = _value(balance_sheet, "loans_and_advances_to_customers", period)

    try:
        quarter = int(period.rsplit("-Q", 1)[1])
    except (IndexError, ValueError):
        quarter = 4
    annualizer = 4 / quarter

    earning_assets = _sum_values(balance_sheet, NIM_ASSET_ITEMS, period)
    prior_earning_assets = _sum_values(balance_sheet, NIM_ASSET_ITEMS, previous_period) if previous_period else earning_assets
    average_earning_assets = (
        (earning_assets + prior_earning_assets) / 2
        if earning_assets is not None and prior_earning_assets is not None else None
    )

    net_profit = _value(income_statement, "net_profit_loss_after_tax", period)
    interest_income = _value(income_statement, "interest_and_similar_income", period)
    net_interest_income = _value(income_statement, "net_interest_income", period)
    raw_interest_expenses = _value(income_statement, "interest_and_similar_expenses", period)
    interest_expenses = abs(raw_interest_expenses) if raw_interest_expenses is not None else None
    operating_income = _value(income_statement, "total_operating_income", period)
    raw_admin_expenses = _value(income_statement, "general_and_admin_expenses", period)
    admin_expenses = abs(raw_admin_expenses) if raw_admin_expenses is not None else None

    funding_items = (
        "due_to_gov_and_loans_from_sbv",
        "deposits_and_loans_from_other_credit_institutions",
        "deposits_from_customers",
        "convertible_bonds_cds_and_other_valuable_papers_issued",
    )
    funded_liabilities = _sum_values(balance_sheet, funding_items, period)
    prior_funded_liabilities = _sum_values(balance_sheet, funding_items, previous_period) if previous_period else funded_liabilities
    average_funded_liabilities = (
        (funded_liabilities + prior_funded_liabilities) / 2
        if funded_liabilities is not None and prior_funded_liabilities is not None else None
    )

    prior_assets = _value(balance_sheet, "total_assets", previous_period) if previous_period else None
    growth_qoq = (
        (assets - prior_assets) / prior_assets * 100
        if assets is not None and prior_assets else None
    )

    return {
        "ETA": _percent(equity, assets),
        "EQ_DEPOSIT": _percent(equity, deposits),
        "GROWTH_QOQ": growth_qoq,
        "EARNING_ASSET_RATIO": _percent(_sum_values(balance_sheet, EARNING_ASSET_ITEMS, period), assets),
        "ACCRUED_INT": _percent(_value(balance_sheet, "accrued_interest_and_fee_receivables", period), assets),
        "CIR": _percent(admin_expenses, operating_income),
        "ROA": _percent(net_profit, assets, annualizer),
        "ROE": _percent(net_profit, equity, annualizer),
        "NIM": _percent(net_interest_income, average_earning_assets, annualizer),
        "YOEA": _percent(interest_income, average_earning_assets, annualizer),
        "COF": _percent(interest_expenses, average_funded_liabilities, annualizer),
        "LDR": _percent(loans, deposits),
    }
