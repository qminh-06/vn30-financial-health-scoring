# Repository Guidance

## Vnstock

This project uses Vnstock generation 6. The supported dependencies are pinned in
`requirements.txt` and use Vnstock's official package index. Do not install the
older `vnstock` 4.x API, `vnai`, or `vnii`; do not add imports of `Finance` or
`register_user`. Financial data collection uses `Fundamental` with an explicit
source and VAS output format.

Source credentials belong in the user's local `.env` or OS credential store.
Never commit credentials or ask the user to paste them into chat.

## Project Structure

- Keep `ratio_engine/` calculations pure: no API requests, database writes, or
  file writes during module import.
- Put Vnstock collection in `data_ingestion/`, persistence in `db/`, and shared
  retry behavior in `utils/retry.py`.
- The API reads persisted ratios from Supabase. AI explanation is optional and
  must not determine the deterministic score.
- RAG is optional and uses PostgreSQL with pgvector; its dependencies are in
  `requirements-rag.txt`.
- The Streamlit UI is optional and uses the API; install `requirements-ui.txt`.

## Configuration

Copy `.env.example` to `.env` and configure only the services being used. Keep
`.env` ignored by Git. Do not add machine-specific paths, downloaded market data,
or generated reports to source control.
