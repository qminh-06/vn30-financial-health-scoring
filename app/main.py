"""FastAPI endpoints for stored bank ratios and optional Gemini analysis."""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Query
import pandas as pd
from pydantic import BaseModel, Field

from ai_analysis.analyze import PROMPT_VERSION, analyze_bank
from db.supabase_reader import (
    get_available_banks,
    get_available_periods,
    get_bank_ratios_by_period,
    get_bank_ratios_history,
    get_peer_comparison,
)
from scoring.score import SCORING_VERSION, compute_bank_health_score

logger = logging.getLogger(__name__)

app = FastAPI(
    title="VN30 Banking Financial Health API",
    description="Bank ratios, deterministic CAMELS-style scoring, and optional AI analysis.",
    version="2.0.0",
)


class BankAnalysisRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=10)
    period_id: str = Field(pattern=r"^\d{4}-Q[1-4]$")
    include_ai: bool = True


class BankHealthResponse(BaseModel):
    symbol: str
    period_id: str
    ratios: dict[str, float]
    score: dict[str, Any]
    ai_explanation: dict[str, Any] | None = None
    versions: dict[str, str]
    disclaimer: str = (
        "Thông tin chỉ phục vụ nghiên cứu, không phải khuyến nghị đầu tư cá nhân hóa."
    )


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "version": app.version}


@app.get("/banks")
def list_banks() -> dict[str, list[dict[str, str]]]:
    return {"banks": get_available_banks()}


@app.get("/periods")
def list_periods() -> dict[str, list[str]]:
    return {"periods": get_available_periods()}


@app.get("/banks/{symbol}/ratios")
def get_bank_ratios(
    symbol: str,
    period_id: str = Query(pattern=r"^\d{4}-Q[1-4]$"),
) -> dict[str, Any]:
    ticker = symbol.upper()
    ratios = get_bank_ratios_by_period(ticker, period_id)
    if not ratios:
        raise HTTPException(status_code=404, detail=f"No ratios found for {ticker} in {period_id}")
    return {
        "symbol": ticker,
        "period_id": period_id,
        "ratios": ratios,
        "score": compute_bank_health_score(ratios),
    }


@app.get("/banks/{symbol}/history")
def get_bank_history(symbol: str) -> dict[str, Any]:
    ticker = symbol.upper()
    history = get_bank_ratios_history(ticker)
    if history.empty:
        raise HTTPException(status_code=404, detail=f"No history found for {ticker}")
    rows = []
    for period_id, values in history.iterrows():
        ratios = {
            str(key): None if pd.isna(value) else float(value)
            for key, value in values.items()
        }
        rows.append({"period_id": str(period_id), "ratios": ratios})
    return {"symbol": ticker, "history": rows}


@app.post("/analyze", response_model=BankHealthResponse)
def analyze_bank_endpoint(payload: BankAnalysisRequest) -> BankHealthResponse:
    symbol = payload.symbol.upper()
    ratios = get_bank_ratios_by_period(symbol, payload.period_id)
    if not ratios:
        raise HTTPException(
            status_code=404,
            detail=f"No financial ratios found for {symbol} in {payload.period_id}",
        )

    score = compute_bank_health_score(ratios)
    explanation = None
    if payload.include_ai:
        try:
            history = get_bank_ratios_history(symbol)
            ratio_history = history.to_dict(orient="index") if not history.empty else {payload.period_id: ratios}
            explanation = analyze_bank(symbol=symbol, ratios_history=ratio_history)
        except Exception:
            logger.exception("AI analysis failed for %s (%s)", symbol, payload.period_id)
            explanation = {"error": "AI explanation unavailable; deterministic score is available."}

    return BankHealthResponse(
        symbol=symbol,
        period_id=payload.period_id,
        ratios=ratios,
        score=score,
        ai_explanation=explanation,
        versions={"scoring_version": SCORING_VERSION, "prompt_version": PROMPT_VERSION},
    )


@app.get("/ranking")
def get_banking_ranking(period_id: str = Query(pattern=r"^\d{4}-Q[1-4]$")) -> dict[str, Any]:
    peer_ratios = get_peer_comparison(period_id)
    if peer_ratios.empty:
        raise HTTPException(status_code=404, detail=f"No bank data found for {period_id}")

    ranking = []
    for symbol, row in peer_ratios.iterrows():
        ratios = row.dropna().to_dict()
        if not ratios:
            continue
        score = compute_bank_health_score(ratios)
        ranking.append({
            "symbol": symbol,
            "ratios": ratios,
            "score": score,
        })
    ranking.sort(key=lambda row: row["score"]["financial_health_score"], reverse=True)
    return {"period_id": period_id, "ranking": ranking}
