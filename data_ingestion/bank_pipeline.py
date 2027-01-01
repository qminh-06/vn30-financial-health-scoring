"""Explicit command-line pipeline for collecting and storing bank ratios.

Importing this module does not contact vnstock or Supabase. Call
``run_bank_pipeline`` to fetch statements and persist the computed data.
"""

import os

from ratio_engine.banking import compute_bank_ratios

BANKS = {
    "ACB": "Ngân hàng TMCP Á Châu",
    "BID": "Ngân hàng TMCP Đầu tư và Phát triển Việt Nam",
    "CTG": "Ngân hàng TMCP Công Thương Việt Nam",
    "HDB": "Ngân hàng TMCP Phát triển TP.HCM",
    "LPB": "Ngân hàng TMCP Bưu điện Liên Việt",
    "MBB": "Ngân hàng TMCP Quân đội",
    "SHB": "Ngân hàng TMCP Sài Gòn - Hà Nội",
    "SSB": "Ngân hàng TMCP Đông Nam Á",
    "STB": "Ngân hàng TMCP Sài Gòn Thương Tín",
    "TCB": "Ngân hàng TMCP Kỹ thương Việt Nam",
    "VCB": "Ngân hàng TMCP Ngoại thương Việt Nam",
    "VIB": "Ngân hàng TMCP Quốc tế Việt Nam",
    "VPB": "Ngân hàng TMCP Việt Nam Thịnh Vượng",
}


def run_bank_pipeline(symbols: list[str], periods: list[str], source: str = "VCI") -> list[dict]:
    """Fetch, calculate, and persist bank ratios for the requested periods."""
    from vnstock import Finance, register_user

    from db.supabase_loader import (
        insert_all_statement_lines,
        insert_ratios,
        seed_all,
        seed_line_items_from_statements,
    )

    normalized_symbols = [symbol.upper() for symbol in symbols]
    unknown = sorted(set(normalized_symbols) - BANKS.keys())
    if unknown:
        raise ValueError(f"Unknown bank symbols: {', '.join(unknown)}")
    if not periods:
        raise ValueError("At least one period is required")

    register_user()
    seed_all({symbol: BANKS[symbol] for symbol in normalized_symbols}, periods)
    output_rows: list[dict] = []

    for symbol in normalized_symbols:
        finance = Finance(symbol=symbol, source=source)
        statements = {
            "balance_sheet": finance.balance_sheet(period="quarter"),
            "income_statement": finance.income_statement(period="quarter"),
            "cash_flow": finance.cash_flow(period="quarter"),
        }
        balance_sheet = statements["balance_sheet"]
        income_statement = statements["income_statement"]
        seed_line_items_from_statements(statements)
        insert_all_statement_lines(symbol, statements, periods)

        available = [
            period for period in periods
            if period in balance_sheet.columns and period in income_statement.columns
        ]
        for index, period in enumerate(available):
            previous = available[index + 1] if index + 1 < len(available) else None
            ratios = compute_bank_ratios(balance_sheet, income_statement, period, previous)
            output_rows.append({
                "symbol": symbol,
                "period": period,
                "ETA_%": ratios["ETA"],
                "equity_to_deposits_%": ratios["EQ_DEPOSIT"],
                "accrued_interest_%": ratios["ACCRUED_INT"],
                "cost_to_income_%": ratios["CIR"],
                "ROA_%": ratios["ROA"],
                "ROE_%": ratios["ROE"],
                "NIM_%": ratios["NIM"],
                "YOEA_%": ratios["YOEA"],
                "COF_%": ratios["COF"],
                "LDR_%": ratios["LDR"],
                "earning_assets_ratio_%": ratios["EARNING_ASSET_RATIO"],
            })

    insert_ratios(output_rows)
    return output_rows


def main() -> None:
    symbols = [item.strip().upper() for item in os.getenv("VN30_BANKS", ",".join(BANKS)).split(",") if item.strip()]
    periods = [item.strip() for item in os.getenv("VN30_PERIODS", "2026-Q2,2026-Q1,2025-Q4,2025-Q3,2025-Q2,2025-Q1,2024-Q4,2024-Q3").split(",") if item.strip()]
    run_bank_pipeline(symbols, periods)


if __name__ == "__main__":
    main()
