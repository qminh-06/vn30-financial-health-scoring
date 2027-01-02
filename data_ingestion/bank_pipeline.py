"""Explicit command-line pipeline for collecting and storing bank ratios.

Importing this module does not contact vnstock or Supabase. Call
``run_bank_pipeline`` to fetch statements and persist the computed data.
"""

import os
import logging

from ratio_engine.banking import compute_bank_ratios
from utils.retry import call_with_retry

logger = logging.getLogger(__name__)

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


def run_bank_pipeline(symbols: list[str], periods: list[str], source: str = "fhsc") -> list[dict]:
    """Fetch, calculate, and persist bank ratios for the requested periods."""
    from vnstock import Fundamental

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

    seed_all({symbol: BANKS[symbol] for symbol in normalized_symbols}, periods)
    output_rows: list[dict] = []

    for symbol in normalized_symbols:
        equity = Fundamental().equity(symbol)
        statements = {}
        try:
            for statement_name in ("balance_sheet", "income_statement", "cash_flow"):
                fetch_statement = getattr(equity, statement_name)
                statements[statement_name] = call_with_retry(
                    fetch_statement,
                    period="quarter",
                    source=source,
                    company_type="bank",
                    format="long",
                    compat="v6",
                )
        except Exception as exc:
            logger.error("Skipping %s after statement retrieval failed: %s", symbol, type(exc).__name__)
            continue
        balance_sheet = statements["balance_sheet"]
        income_statement = statements["income_statement"]
        seed_line_items_from_statements(statements)
        insert_all_statement_lines(symbol, statements, periods)

        available = [
            period for period in periods
            if period in _periods(balance_sheet) and period in _periods(income_statement)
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
                "growth_qoq_%": ratios["GROWTH_QOQ"],
                "earning_assets_ratio_%": ratios["EARNING_ASSET_RATIO"],
            })

    insert_ratios(output_rows)
    return output_rows


def _periods(frame) -> set[str]:
    """Return statement periods from Vnstock v6 long or wide output."""
    if "report_period" in frame.columns:
        return set(frame["report_period"].dropna().astype(str))
    if "period" in frame.columns:
        return set(frame["period"].dropna().astype(str))
    metadata = {"item_id", "item_name", "item_value", "id", "item", "name", "order", "level", "unit", "line_code"}
    return {str(column) for column in frame.columns if str(column) not in metadata}


def main() -> None:
    symbols = [item.strip().upper() for item in os.getenv("VN30_BANKS", ",".join(BANKS)).split(",") if item.strip()]
    periods = [item.strip() for item in os.getenv("VN30_PERIODS", "2026-Q2,2026-Q1,2025-Q4,2025-Q3,2025-Q2,2025-Q1,2024-Q4,2024-Q3").split(",") if item.strip()]
    run_bank_pipeline(symbols, periods)


if __name__ == "__main__":
    main()
