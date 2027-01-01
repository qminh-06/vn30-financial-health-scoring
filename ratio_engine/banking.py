"""Pure quarterly ratio calculations for bank financial statements."""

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


def _value(frame, item_id: str, period: str) -> float:
    if frame is None or period not in frame.columns or "item_id" not in frame.columns:
        return 0.0
    values = frame.loc[frame["item_id"] == item_id, period]
    if values.empty or values.iloc[0] is None:
        return 0.0
    value = values.iloc[0]
    try:
        return 0.0 if value != value else float(value)
    except (TypeError, ValueError):
        return 0.0


def _percent(numerator: float, denominator: float) -> float | None:
    return numerator / denominator * 100 if denominator else None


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

    earning_assets = sum(_value(balance_sheet, item, period) for item in NIM_ASSET_ITEMS)
    prior_earning_assets = (
        sum(_value(balance_sheet, item, previous_period) for item in NIM_ASSET_ITEMS)
        if previous_period else earning_assets
    )
    average_earning_assets = (earning_assets + prior_earning_assets) / 2

    net_profit = _value(income_statement, "net_profit_loss_after_tax", period)
    interest_income = _value(income_statement, "interest_and_similar_income", period)
    net_interest_income = _value(income_statement, "net_interest_income", period)
    interest_expenses = abs(_value(income_statement, "interest_and_similar_expenses", period))
    operating_income = _value(income_statement, "total_operating_income", period)
    admin_expenses = abs(_value(income_statement, "general_and_admin_expenses", period))

    funded_liabilities = sum(_value(balance_sheet, item, period) for item in (
        "due_to_gov_and_loans_from_sbv",
        "deposits_and_loans_from_other_credit_institutions",
        "deposits_from_customers",
        "convertible_bonds_cds_and_other_valuable_papers_issued",
    ))
    prior_funded_liabilities = funded_liabilities
    if previous_period:
        prior_funded_liabilities = sum(_value(balance_sheet, item, previous_period) for item in (
            "due_to_gov_and_loans_from_sbv",
            "deposits_and_loans_from_other_credit_institutions",
            "deposits_from_customers",
            "convertible_bonds_cds_and_other_valuable_papers_issued",
        ))
    average_funded_liabilities = (funded_liabilities + prior_funded_liabilities) / 2

    return {
        "ETA": _percent(equity, assets),
        "EQ_DEPOSIT": _percent(equity, deposits),
        "EARNING_ASSET_RATIO": _percent(
            sum(_value(balance_sheet, item, period) for item in EARNING_ASSET_ITEMS), assets
        ),
        "ACCRUED_INT": _percent(_value(balance_sheet, "accrued_interest_and_fee_receivables", period), assets),
        "CIR": _percent(admin_expenses, operating_income),
        "ROA": _percent(net_profit * annualizer, assets),
        "ROE": _percent(net_profit * annualizer, equity),
        "NIM": _percent(net_interest_income * annualizer, average_earning_assets),
        "YOEA": _percent(interest_income * annualizer, average_earning_assets),
        "COF": _percent(interest_expenses * annualizer, average_funded_liabilities),
        "LDR": _percent(loans, deposits),
    }
