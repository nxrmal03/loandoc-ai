# LoanDoc AI

Question answering over a user's own loan documents. FastAPI, Chroma, SQLite and Gemini in `backend/`; React, Vite and Tailwind in `frontend/`. Deployed to Render (backend) and Vercel (frontend).

## Commands

- Backend tests, no API key needed: `cd backend && pytest -q`
- Backend server: `cd backend && uvicorn main:app --reload --port 8000`
- Check the real Gemini key and model names: `cd backend && python -m app.manage check-models`
- Frontend: `cd frontend && npm run dev`, `npm run lint`, `npm run build`

## Rules

- Loan documents are private. Every read, search and delete of a document filters by the signed-in user's id. Never log document text, questions, answers, passwords or tokens.
- Tests never call Gemini. Use the fakes in `backend/app/tests/fakes.py`.
- Use the current Gemini model names in `backend/app/core/config.py`. Check Google's documentation before changing one, not memory. Changing the embedding model means re-indexing every document.
- Read model replies with `.text`, because Gemini 3 returns `.content` as a list.
- The backend must run as a single process: Chroma is embedded, and rate limits live in memory.
- Route handlers that do blocking work are plain `def`, not `async def`.
- Keep `.env.example`, `render.yaml` and the README settings table in step with `config.py`.
