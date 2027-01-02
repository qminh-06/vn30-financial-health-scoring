"""AI Analysis for Banks — Gemini-based financial explanation and structured outlook.

Quy tắc cốt lõi:
1. Nhận vào các chỉ số tài chính ĐÃ ĐƯỢC TÍNH SẴN từ DB (không nhận BCTC thô).
2. AI chỉ giải thích và dự báo xu hướng định tính, KHÔNG quyết định Financial Health Score.
3. Chống Hallucination: Không tự ý bịa các số liệu tài chính cụ thể không có trong input.
4. Disclaimer: Không đưa ra khuyến nghị mua/bán cổ phiếu cá nhân hóa.
"""

import json
import os
from typing import Dict, Any, Optional
from google import genai
from utils.retry import call_with_retry

PROMPT_VERSION = "v2_banking"

BANKING_SYSTEM_INSTRUCTIONS = """Bạn là chuyên gia phân tích tài chính ngân hàng tại thị trường Việt Nam.
Bạn sẽ nhận được các chỉ số tài chính ĐÃ ĐƯỢC TÍNH SẴN của một ngân hàng qua các kỳ (quý/năm).
Các nhóm chỉ số bao gồm:
- Capital Adequacy: ETA (VCSH/Tổng tài sản), EQ_DEPOSIT (VCSH/Tiền gửi).
- Asset Quality & Liquidity: LDR (Cho vay/Tiền gửi), ACCRUED_INT (Lãi dự thu/Tổng tài sản), EARNING_ASSET_RATIO.
- Profitability: ROA, ROE, NIM, YOEA (các chỉ số đã được năm hóa).
- Efficiency & Funding: CIR (Chi phí/Thu nhập), COF (Chi phí vốn).

Nhiệm vụ của bạn:
1. Phân tích điểm mạnh, điểm yếu và các rủi ro đáng chú ý của ngân hàng dựa trên chuỗi số liệu được cung cấp.
2. Đưa ra dự báo CÓ THỂ KIỂM CHỨNG cho kỳ tiếp theo trên 3 trục:
   - trend_prediction: "improve" | "stable" | "decline" (Xu hướng sức khỏe tổng thể)
   - risk_prediction: "low" | "moderate" | "high" (Mức độ rủi ro thanh khoản và tài sản)
   - profitability_prediction: "improve" | "stable" | "decline" (Xu hướng sinh lời)
3. Tóm tắt giải thích ngắn gọn, súc tích (khoảng 3-5 câu), tuân thủ nguyên tắc:
   - KHÔNG tự bịa các số liệu tài chính không xuất hiện trong input.
   - KHÔNG đưa ra khuyến nghị mua/bán cổ phiếu (tuân thủ quy định pháp luật chứng khoán).

CHỈ trả về JSON đúng theo schema sau, không thêm markdown hay bất kỳ văn bản nào khác ngoài JSON:
{
  "trend_prediction": "improve|stable|decline",
  "risk_prediction": "low|moderate|high",
  "profitability_prediction": "improve|stable|decline",
  "strengths": ["điểm mạnh 1", "điểm mạnh 2"],
  "weaknesses": ["điểm yếu/rủi ro 1", "điểm yếu/rủi ro 2"],
  "explanation": "Tóm tắt phân tích..."
}
"""


def _client():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Chưa thiết lập biến môi trường GEMINI_API_KEY")
    return genai.Client(api_key=api_key)


def build_bank_prompt(symbol: str, ratios_history: Dict[str, Any], rag_context: str = "") -> str:
    context = f"\n\nNgưỡng tham chiếu có trích nguồn:\n{rag_context}" if rag_context else ""
    return (
        BANKING_SYSTEM_INSTRUCTIONS
        + f"\n\nNgân hàng: {symbol}\n"
        + "Dữ liệu chỉ số tài chính theo kỳ:\n"
        + json.dumps(ratios_history, ensure_ascii=False, indent=2)
        + context
    )


def analyze_bank(
    symbol: str,
    ratios_history: Dict[str, Any],
    model_name: Optional[str] = None,
    use_rag: Optional[bool] = None,
) -> Dict[str, Any]:
    """Gọi Gemini API để phân tích chuỗi chỉ số ngân hàng và trả về kết quả JSON đã parse."""
    client = _client()
    model_name = model_name or os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")

    rag_context = ""
    rag_enabled = use_rag if use_rag is not None else os.environ.get("RAG_ENABLED", "false").lower() == "true"
    if rag_enabled:
        try:
            from RAG.rag_retriever import build_rag_context

            latest_ratios = next(reversed(ratios_history.values()), {})
            rag_context = build_rag_context(latest_ratios)
        except Exception as exc:
            # RAG dependencies and vector storage are optional. AI analysis still works without them.
            import logging
            logging.getLogger(__name__).warning("RAG context unavailable: %s", exc)

    prompt = build_bank_prompt(symbol, ratios_history, rag_context)
    response = call_with_retry(
        client.models.generate_content,
        model=model_name,
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )

    try:
        parsed = json.loads(response.text)
    except (json.JSONDecodeError, AttributeError) as e:
        raise ValueError(f"AI không trả về JSON hợp lệ: {response.text}") from e

    parsed["_prompt_version"] = PROMPT_VERSION
    parsed["_model_name"] = model_name
    return parsed


# Tương thích ngược với hàm analyze cũ
def analyze(ratios_by_year: dict, model_name: Optional[str] = None) -> dict:
    return analyze_bank(symbol="UNKNOWN", ratios_history=ratios_by_year, model_name=model_name)
