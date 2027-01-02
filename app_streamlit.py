"""Data-backed Streamlit dashboard for the bank health API."""

import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from analysis.ta_module import compute_ta_indicators, get_latest_ta_signals
from scoring.score import compute_bank_health_score
from valuation.bank_valuation import generate_valuation_scenarios

st.set_page_config(page_title="VN30 Bank Health", layout="wide")

API_URL = os.getenv("VN30_API_URL", "http://localhost:8000").rstrip("/")
DATA_DIR = Path(os.getenv("VN30_DATA_DIR", "data/vcb"))
HTTP_TIMEOUT = 12


def api_get(path: str, params: dict | None = None):
    response = requests.get(f"{API_URL}{path}", params=params, timeout=HTTP_TIMEOUT)
    response.raise_for_status()
    return response.json()


def api_post(path: str, payload: dict):
    response = requests.post(f"{API_URL}{path}", json=payload, timeout=HTTP_TIMEOUT)
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=45)
def load_banks() -> list[dict]:
    return api_get("/banks")["banks"]


@st.cache_data(ttl=45)
def load_periods() -> list[str]:
    return api_get("/periods")["periods"]


@st.cache_data(ttl=45)
def load_ratios(symbol: str, period_id: str) -> dict:
    return api_get(f"/banks/{symbol}/ratios", {"period_id": period_id})


@st.cache_data(ttl=45)
def load_history(symbol: str) -> list[dict]:
    return api_get(f"/banks/{symbol}/history")["history"]


def show_ta(symbol: str) -> None:
    filename = f"{symbol.lower()}_price_daily.csv"
    candidates = (DATA_DIR / filename, DATA_DIR / symbol.lower() / filename, Path("data/vcb") / filename)
    path = next((candidate for candidate in candidates if candidate.exists()), candidates[0])
    if not path.exists():
        st.info(f"Chưa có dữ liệu giá cục bộ tại `{path}`. Chạy collector cho mã {symbol} để tạo dữ liệu TA.")
        return

    prices = pd.read_csv(path)
    prices.columns = [str(column).lower() for column in prices.columns]
    if "date" in prices.columns and "time" not in prices.columns:
        prices = prices.rename(columns={"date": "time"})
    indicators = compute_ta_indicators(prices)
    latest = get_latest_ta_signals(indicators)

    first, second, third = st.columns(3)
    first.metric("Giá đóng cửa", f"{latest['close_price']:,.0f}")
    second.metric("RSI 14", latest["RSI"], latest["RSI_status"])
    third.metric("Xu hướng", latest["trend_status"])

    chart = go.Figure()
    chart.add_trace(go.Scatter(x=indicators.get("time", indicators.index), y=indicators["close"], name="Close"))
    for column in ("SMA20", "SMA50", "SMA200"):
        chart.add_trace(go.Scatter(x=indicators.get("time", indicators.index), y=indicators[column], name=column))
    chart.update_layout(height=420, xaxis_title="Ngày", yaxis_title="Giá", legend_title="Chỉ báo")
    st.plotly_chart(chart, use_container_width=True)
    st.json(latest)


st.title("VN30 Banking Financial Health")
st.caption(f"API: {API_URL}")

try:
    banks = load_banks()
    periods = load_periods()
except requests.RequestException as exc:
    st.error(f"Không kết nối được API hoặc Supabase: {exc}")
    st.code("uvicorn app.main:app --reload")
    st.stop()

if not banks or not periods:
    st.warning("API chưa có danh sách ngân hàng hoặc kỳ báo cáo.")
    st.stop()

bank_names = {f"{bank['symbol']} — {bank['bank_name']}": bank["symbol"] for bank in banks}
selected_bank = st.sidebar.selectbox("Ngân hàng", list(bank_names))
symbol = bank_names[selected_bank]
period_id = st.sidebar.selectbox("Kỳ báo cáo", periods)

try:
    report = load_ratios(symbol, period_id)
except requests.RequestException as exc:
    st.error(f"Không tải được dữ liệu {symbol} {period_id}: {exc}")
    st.stop()

ratios = report["ratios"]
score = report["score"]
tabs = st.tabs(["Sức khỏe tài chính", "Lịch sử", "Định giá", "Phân tích kỹ thuật", "Xếp hạng"])

with tabs[0]:
    st.subheader(f"{symbol} · {period_id}")
    columns = st.columns(5)
    for column, metric in zip(columns, (
        "financial_health_score", "capital_adequacy_score", "asset_quality_score",
        "profitability_score", "efficiency_score",
    )):
        column.metric(metric.replace("_", " ").title(), score[metric])
    st.dataframe(
        pd.DataFrame([{"Chỉ số": key, "Giá trị": value} for key, value in ratios.items()]),
        hide_index=True,
        use_container_width=True,
    )
    if st.button("Tạo giải thích AI", type="primary"):
        try:
            analysis = api_post("/analyze", {"symbol": symbol, "period_id": period_id, "include_ai": True})
            st.json(analysis["ai_explanation"])
        except requests.RequestException as exc:
            st.error(f"Phân tích AI thất bại: {exc}")

with tabs[1]:
    try:
        history = load_history(symbol)
        history_rows = []
        for row in history:
            row_score = compute_bank_health_score(row["ratios"])
            history_rows.append({"Kỳ": row["period_id"], **row["ratios"], "Health score": row_score["financial_health_score"]})
        history_df = pd.DataFrame(history_rows)
        if history_df.empty:
            st.info("Không có lịch sử.")
        else:
            st.plotly_chart(px.line(history_df, x="Kỳ", y="Health score", markers=True), use_container_width=True)
            st.dataframe(history_df, hide_index=True, use_container_width=True)
    except requests.RequestException as exc:
        st.warning(f"Không tải được lịch sử: {exc}")

with tabs[2]:
    st.caption("Nhập BVPS và giá thị trường để tính kịch bản theo P/B. Đây là giả định do người dùng nhập.")
    bvps = st.number_input("Giá trị sổ sách mỗi cổ phiếu (VND)", min_value=0.0, value=0.0, step=500.0)
    current_price = st.number_input("Giá thị trường (VND)", min_value=0.0, value=0.0, step=500.0)
    default_roe = ratios.get("ROE")
    default_roe_pct = float(default_roe) if default_roe is not None else 0.0
    base_roe_pct = st.number_input("ROE cơ sở giả định (%)", min_value=0.0, value=default_roe_pct, step=0.5)
    scenarios = generate_valuation_scenarios(
        bvps=bvps,
        current_price=current_price,
        base_roe=base_roe_pct / 100,
    )
    scenario_frame = pd.DataFrame([
        {"Kịch bản": row["name"], "ROE giả định": row["roe"], "Target P/B": row["target_pb"],
         "Giá mục tiêu": row["target_price"], "Upside (%)": row["upside"]}
        for row in scenarios.values()
    ])
    st.dataframe(scenario_frame, hide_index=True, use_container_width=True)

with tabs[3]:
    show_ta(symbol)

with tabs[4]:
    try:
        ranking = api_get("/ranking", {"period_id": period_id})["ranking"]
        ranking_rows = [{"Mã": row["symbol"], **row["score"]} for row in ranking]
        st.dataframe(pd.DataFrame(ranking_rows), hide_index=True, use_container_width=True)
    except requests.RequestException as exc:
        st.warning(f"Không tải được bảng xếp hạng: {exc}")
