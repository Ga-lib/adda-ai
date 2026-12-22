# Adda

A personal AI assistant for chat in Bangla and English, on your computer and phone.
It can answer from your own PDF and text files and show the page each answer came from.
It keeps your chat history and files' text in its own database. The model runs behind an OpenAI-style
API, so the provider can be changed in the settings.

## Privacy

- History is stored where Adda runs.
- Each question, with recent messages from the same chat, is sent to the model
  provider you choose.
- With **Answer from my files** on, up to five matching passages from your files are sent
  with the question. Removing a file deletes its text and its citations.
- Everything except the login page needs your access code. Even so, keep the port private.

## Run in GitHub Codespaces

1. Add your Groq key as a [Codespaces secret](https://github.com/settings/codespaces)
   named `ADDA_LLM_KEY`, and allow it for this repository. Add `ADDA_ACCESS_CODE`, a code
   of at least 8 characters that you choose, in the same way.
2. On the repository page choose **Code**, **Codespaces**, **Create codespace on main**.
3. Adda builds, starts and opens in a new tab. Enter your access code.

**On your phone:** open the same address and sign in to GitHub when asked. Keep the port's
visibility on **Private**. To install Adda, use the browser menu and choose
**Add to Home screen**.

A codespace stops after some idle time. Open it again to continue; history is kept until
you delete the codespace.

## Run on your own machine

Needs [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 22 or newer. Copy
`.env.example` to `.env` and fill it in, then:

```
cd web
npm ci
npm run build
cd ..
uv run --env-file .env uvicorn backend.main:app
```

Open http://127.0.0.1:8000.

## Your files

Adda reads PDF, .txt and .md files up to 20 MB and finds passages by keyword. Scanned PDFs
have no text, so they cannot be read yet.

## Test

```
uv run pytest
cd web
npx playwright install chromium
npm test
```

The tests use a fake provider. The one live test runs only when `ADDA_LLM_KEY` is set.
Build the web app before `npm test`.
