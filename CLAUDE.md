# LoanDoc AI

Question answering over a user's own loan documents. FastAPI, Chroma, SQLite and Groq in `backend/`; React, Vite and Tailwind in `frontend/`. Deployed to Render (backend) and Vercel (frontend).

## Commands

- Backend tests, no API key needed: `cd backend && pytest -q`
- Backend server: `cd backend && uvicorn main:app --reload --port 8000`
- Check the real API key and model names: `cd backend && python -m app.manage check-models`
- Frontend: `cd frontend && npm run dev`, `npm run lint`, `npm run build`

## Rules

- Loan documents are private. Every read, search and delete of a document filters by the signed-in user's id. Never log document text, questions, answers, passwords or tokens.
- Tests never call a chat model or download one. Use the fakes in `backend/app/tests/fakes.py`.
- Search embeddings and OCR run locally, so whole documents never leave the server. Changing the search model means re-indexing every document.
- Check the provider's documentation before changing a chat model name, not memory. Prompts must fit Groq's free limit of 8,000 tokens a minute.
- Read model replies with `.text`, because some models return `.content` as a list.
- The backend must run as a single process: Chroma is embedded, and rate limits live in memory.
- Route handlers that do blocking work are plain `def`, not `async def`.
- Keep `.env.example`, `render.yaml` and the README settings table in step with `config.py`.

## Interface

- Follow `design-system/loandoc-ai/MASTER.md` for colours, type and behaviour. The UI/UX Pro Max plugin is enabled in `.claude/settings.json`; the design file wins where they differ.
