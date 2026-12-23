# Adda

A personal AI assistant for chat in Bangla and English, on your computer and phone.
It can answer from your own PDF and text files and show the page each answer came from.
It keeps your chat history and files' text in its own database. The model runs behind an OpenAI-style
API, so the provider can be changed in the settings.

## Privacy

- History is stored where Adda runs.
- Each question, with recent messages from the same chat, is sent to the model
  provider you choose.
- When Adda uses your files, the matching passages are sent with the question. Removing a file deletes its text and its citations.
- When you talk, the recording is sent to the model provider to be written down. Adda does
  not keep it. Some browser voices work online, so the browser's maker may receive the text
  they read.
- Facts you ask Adda to remember are sent with every question until you remove them.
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

Adda also searches your files by itself when a question seems to need them. Turn on
**Answer from my files** to make it answer only from them.

## Tools

- **Sums** are worked out exactly by a calculator, not guessed by the model.
- **Memory:** ask Adda to remember something and it is used in later chats. See or forget
  each fact under **Memory** in the chat list. Text inside your files cannot add memories.
- **Python:** press **Run** under a Python program in a reply. It runs in your browser, has no
  network access and is stopped after 10 seconds. Only Python's own modules are available.
  Python ([Pyodide](https://pyodide.org), MPL-2.0) is about 13 MB the first time.

## Voice

Press the microphone to talk and press it again to finish. Your words appear in the message
box, so you can correct them before sending. **Listen** reads a reply, and **Read aloud** reads
each new one.

**Bangla speech is experimental.** Measured on 22 December 2026 with 20 clips from
[FLEURS](https://huggingface.co/datasets/google/fleurs) (recorded sentences, 10 per language),
using `whisper-large-v3` on Groq:

| Language | Words wrong | Letters wrong | Typical time to text |
|---|---|---|---|
| English | 5% | 3% | 0.3 s |
| Bangla | 71% | 33% | 1.0 s |

Bangla is often spelled by sound, and long sentences can be cut off. Keep them short, and check
the words before you send.

Replies use the voices of your device or browser. If there is no Bangla voice, Adda says so: on
a phone, add one in the text-to-speech settings. The microphone needs an https address, or
localhost.

## Test

```
uv run pytest
cd web
npx playwright install chromium
npm test
```

The tests use a fake provider. The one live test runs only when `ADDA_LLM_KEY` is set.
Build the web app before `npm test`.
