# VN30 Banking Financial Health Scoring

Project modules for collecting Vietnamese bank statements, calculating auditable
financial ratios, scoring bank health, optional Gemini explanations, historical
evaluation, and VCB valuation research.

## Pipeline

```text
vnstock statements -> ratio_engine.banking -> scoring -> optional Gemini analysis
                         |                       |
                         +-> Supabase storage     +-> evaluation
```

`ratio_engine.compute` contains pure generic company ratio functions.
`ratio_engine.banking` computes CAMELS-style bank ratios from vnstock statement
frames. Neither module connects to a service or writes files. Data collection
and persistence live under `data_ingestion/` and `db/`.

## Install

Use Python 3.10 or newer and install the base dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

The base requirements pin Vnstock generation 6 and `vnstock-oapi` and configure
the official Vnstock package index. Vnstock 6 requires source credentials issued
by the data source you choose; configure them locally as described in the
Vnstock documentation.

Set `GEMINI_API_KEY` to enable AI explanations. Set `SUPABASE_URL` and
`SUPABASE_SERVICE_ROLE_KEY` only when using the Supabase persistence helpers.
Keep `.env` private; it is ignored by Git.

For optional retrieval augmented analysis backed by PostgreSQL/pgvector, install
`requirements-rag.txt`, configure `DATABASE_URL`, `OPENAI_API_KEY`, and set
`RAG_ENABLED=true`. Without RAG enabled, the API has no vector database
dependency at runtime. Build or refresh the local Markdown index with
`python -m RAG.build_index` after PostgreSQL/pgvector is available.

## Run

Start the API:

```powershell
uvicorn app.main:app --reload
```

The health endpoint is `GET /health`; API documentation is available at
`/docs`. `POST /analyze` accepts one bank period:

```json
{
  "symbol": "VCB",
  "period_id": "2025-Q4",
  "include_ai": false
}
```

The request reads ratios from Supabase, scores them, and returns an optional AI
explanation. `GET /banks`, `GET /periods`, `GET /banks/{symbol}/ratios`, and
`GET /ranking` expose the stored bank data.

Collect VCB statements and daily prices with
`python data_ingestion/collect_vcb_data.py`. The collector writes CSV files
under `data/vcb/` by default. Use the `VN30_*` environment variables in `.env`
to change ticker, date range, or output folder.

The bank-wide pipeline can be started explicitly with
`python -m data_ingestion.bank_pipeline`. Configure `VN30_BANKS` and
`VN30_PERIODS` as comma-separated values; it requires Supabase credentials.

Install `requirements-ui.txt`, start the API, and launch the data-backed
dashboard with `streamlit run app_streamlit.py`.

## Modules

- `ratio_engine/`: pure generic and bank-specific calculations.
- `scoring/`: deterministic CAMELS-style bank health score.
- `ai_analysis/`: Gemini structured explanation; never computes the score.
- `RAG/`: optional pgvector retrieval and the ratio benchmark knowledge base.
- `valuation/`, `analysis/`: bank valuation scenarios, technical indicators, and
  research recommendation helpers.
- `data_ingestion/`, `db/`: collection and Supabase persistence/access.
- `evaluation/`: historical classification and score metrics.
- `tests/`: existing unit tests.

The previous Streamlit page and text report contained fixed illustrative values
and did not use the live pipeline, so they were removed. The RAG notebook's
reusable indexing steps are now available as `RAG/build_index.py`.

## Scope note

Financial figures and valuation outputs depend on their input data and
assumptions. The research modules do not provide personalized investment advice.
