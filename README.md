# LoanDoc AI

Upload your loan documents (PDF or DOCX) and ask questions about them. Answers come from your own documents, with the passages that were used.

- `backend/`: FastAPI, Chroma (embedded vector store), SQLite, Google Gemini
- `frontend/`: React, TypeScript, Vite, Tailwind CSS

## Run it locally

You need Git, Python 3.13, Node.js (20.19+, 22.13+ or 24+) and a Gemini API key.

### 1. Get a Gemini key

Sign in at [Google AI Studio](https://aistudio.google.com/apikey) and create an API key. Read [Privacy](#privacy) before you use real documents: it matters whether the key is on the free or the paid tier.

The default models all have a [free tier](https://ai.google.dev/gemini-api/docs/pricing), so no billing is needed to try the app. Your project's limits are on the [rate limit page](https://aistudio.google.com/rate-limit). When a per-minute limit is reached, uploads wait and carry on, so long or scanned documents take a few minutes. A follow-up question uses two requests.

### 2. Backend (macOS or Linux)

```bash
git clone https://github.com/nxrmal03/loandoc-ai.git
cd loandoc-ai
cp .env.example backend/.env        # then put your key after GOOGLE_API_KEY=
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
python -m app.manage check-models    # calls each model once with your key
uvicorn main:app --reload --port 8000
```

On Windows PowerShell, create the environment with `py -3.13 -m venv .venv`, activate it with `.\.venv\Scripts\Activate.ps1`, and use `copy` in place of `cp`.

On a Mac with Apple silicon, the pinned packages need macOS 14 or later.

`check-models` prints `OK` or `FAILED` for each model. Fix any failure before going on.

### 3. Frontend

In a second terminal, from the repository folder:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173> and create an account (the password needs 10 characters or more). The development server passes `/api` requests to port 8000. API documentation is at <http://localhost:8000/docs>.

## Tests and checks

```bash
cd backend && pytest -q                 # virtual environment active; no API key needed
cd frontend && npm run lint && npm run build
```

The tests replace Gemini with offline stand-ins, so they do not show that your key or the model names work. `check-models` does that. GitHub Actions runs the tests, lint, build and dependency audits on every pull request and push to `main`.

## How it works

1. **Upload.** Text is read from the PDF or DOCX, including DOCX tables. PDF pages that are scanned images are sent to Gemini to be transcribed.
2. **Index.** The text is split into overlapping chunks, embedded with Gemini and stored in Chroma, tagged with your user id. Account and document records are in SQLite.
3. **Ask.** A follow-up question is first rewritten so that it stands alone. Chroma searches only your own chunks (or the documents you select). Passages below the relevance threshold are dropped.
4. **Answer.** Gemini is told to answer only from those passages and to ignore instructions inside them. If the main model fails, the fallback model is tried. With no relevant passage, the app says it does not know.

A language model can still be wrong. Check important figures against the document itself.

## Settings

The backend reads environment variables, or `backend/.env`. Start the server from `backend/`, because the file and the relative paths are resolved from there.

| Variable | Default | Meaning |
|---|---|---|
| `GOOGLE_API_KEY` | required | Gemini API key |
| `CHROMA_DB_PATH` | `./chroma_db` | Vector store folder |
| `UPLOAD_DIR` | `./data/uploads` | Uploaded files |
| `DATABASE_PATH` | `./data/loandoc.db` | Accounts, sessions and document records |
| `CHUNK_SIZE` | `1000` | Characters per chunk |
| `CHUNK_OVERLAP` | `200` | Characters shared by neighbouring chunks |
| `RETRIEVAL_TOP_K` | `5` | Most passages retrieved per question |
| `MIN_RELEVANCE` | `0.5` | Cosine similarity below which a passage is ignored |
| `PRIMARY_LLM` | `gemini-3.5-flash-lite` | Model that answers |
| `FALLBACK_LLM` | `gemini-3.1-flash-lite` | Used when the primary fails |
| `EMBEDDING_MODEL` | `models/gemini-embedding-001` | Changing it means uploading every document again |
| `OCR_MAX_PAGES` | `60` | Most scanned pages per PDF |
| `SIGNUP_CODE` | empty | When set, needed to register |
| `SESSION_DAYS` | `7` | How long a sign-in lasts |
| `MAX_DOCUMENTS_PER_USER` | `100` | Document limit per account |
| `QUERIES_PER_MINUTE` | `20` | Question limit per account |
| `UPLOADS_PER_HOUR` | `30` | Upload limit per account |
| `CORS_ORIGINS` | `http://localhost:5173` | Browser origins allowed to call the API, comma-separated |

The frontend has one setting, `VITE_API_URL`: the address of the backend, such as `https://your-service.onrender.com`, without `/api`. Leave it unset for local development.

## Deploy

Deploy the backend first, then the frontend.

### Backend on Render

**This costs money.** `render.yaml` asks for the `0.5c-512mb` plan ($7 a month) and a 1 GB disk ($0.25 per GB a month), [as listed](https://render.com/pricing) in December 2026. The disk keeps accounts and documents between restarts, and Render's [free plan](https://render.com/docs/free) cannot have one.

1. In Render, choose **New > Blueprint** and pick your copy of this repository.
2. Enter `GOOGLE_API_KEY` when asked. Set `SIGNUP_CODE` to a long random value so that strangers cannot register and use your key; leave it empty only if anyone should be able to.
3. When the deploy finishes, open `https://<your-service>.onrender.com/api/health`. It should report `"status":"ok"`.
4. In the service's **Shell** tab, run `python -m app.manage check-models`.

`render.yaml` sets `CORS_ORIGINS` to `https://loandoc-ai.vercel.app`. If your site has another address, change it there (a later Blueprint sync would undo a change made only in the dashboard).

### Frontend on Vercel

1. Import the repository and set **Root Directory** to `frontend`.
2. Add the environment variable `VITE_API_URL` with your Render address.
3. Deploy, and check that the site's address is listed in `CORS_ORIGINS` on the backend.

`VITE_API_URL` is built into the site, so redeploy after changing it. Vercel preview deployments have their own addresses, which the backend rejects unless you add them to `CORS_ORIGINS`.

## Administration

There is no password reset by email. To reset one, run this from `backend/` (on Render, in the Shell tab):

```bash
python -m app.manage reset-password someone@example.com
```

It asks for the new password and signs that user out everywhere.

## Privacy

- **Google receives your content.** Document text, file names, images of scanned pages, questions and recent conversation messages are sent to Google's Gemini API.
- **The key's tier matters.** Under Google's [Gemini API terms](https://ai.google.dev/gemini-api/terms), content sent through unpaid (free tier) services may be used to improve Google's products and may be read by human reviewers, and Google says not to submit sensitive or personal information to them. Use a key with billing enabled for real loan documents, and read the current terms.
- **Stored unencrypted by the app.** Uploaded files, their extracted text and the database sit on the server's disk. The app does not encrypt them. Passwords are stored as scrypt hashes.
- **Conversations are not stored** on the server. The browser sends the recent messages with each follow-up.
- Deleting a document removes its file, its record and its text, including left-over copies inside the database files. Its embedding vectors (numbers, not text) can remain for a while, as can any disk snapshots your host keeps.
- If you ran the earlier version of this app on the same disk, its files and index are still there. This version neither shows nor deletes them.

## Known limits

- One server process only, so it cannot be scaled out. Rate limits reset on restart.
- Files up to 25 MB, up to 60 scanned pages per PDF and 8 MB per scanned page, and up to 5,000 chunks (roughly 4 million characters) per document.
- One upload is processed at a time. Others wait for up to a minute and are then asked to try again.
- The search index of all users' documents sits in memory, so many large documents need a bigger server than 512 MB.
- Sign-in and sign-up are limited per email and per internet address. The address is only recognised on Render or with no proxy in front, so behind another proxy adapt `backend/app/core/client_ip.py`.
- A large attack from many addresses can still block new sign-ins for a while. People already signed in are not affected.
- The 1 GB disk fills quickly with large files. It can be enlarged in Render, but not shrunk.
- No email verification and no password reset by email.
- Documents uploaded to the earlier version of this app have no owner and must be uploaded again.
- The pinned `chromadb` and `orjson` versions have published advisories with no fixed release yet; see `.github/workflows/ci.yml`.
- Intel Macs get older versions of a few packages, including a `cryptography` release with known advisories. Use that for local development only.

## Changing dependencies

`backend/requirements.txt` pins the direct dependencies and `backend/constraints.txt` pins everything. The top of `constraints.txt` explains how to regenerate it.

## Agent team prompt

[docs/agent-team-prompt.md](docs/agent-team-prompt.md) is a prompt for working on this project with a team of Claude Code agents.
