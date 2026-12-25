# আড্ডা (Adda)

[![test](https://github.com/Ga-lib/adda-ai/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/Ga-lib/adda-ai/actions/workflows/test.yml)

A personal AI assistant for Bangla and English, on your computer and phone. It answers from
your own files and shows the page, and it keeps your history in your own database.

![Adda answers in Bangla and English, cites pages from files, does a sum, remembers a fact and runs Python](docs/demo.gif)

**[Try the live demo](https://adda-7tgv.onrender.com)**, no account needed. The first visit can take about a minute, because
the free server sleeps when nobody uses it.

[Watch it as a video](docs/demo.mp4). The files and rules in it are made-up samples.

- **Chat** in Bangla or English, with replies that appear as they are written.
- **Your files:** answers from your PDF and text files, with the page and the exact passage.
- **Tools:** exact sums, a memory you can see and clear, and Python that runs in your browser.
- **Voice:** talk instead of typing, and listen to replies. Bangla speech is experimental.
- **Your choice of model:** any provider with an OpenAI-style API. The default is Groq's free plan.

In a small test, 20 of 20 answers from files had the right fact and the right page. See the
[benchmark](docs/benchmark.md), with its limits.

| An answer with its page, on a phone | Python that runs in the browser |
|---|---|
| <img src="docs/phone-files.png" width="260" alt="A Bangla answer about guest parking, with the passage from page 2 of the file"> | <img src="docs/phone-python.png" width="260" alt="A short Python program and its output, the 7 times table"> |

## Run on your own computer

Needs [git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and
[Node.js](https://nodejs.org) 22 or newer, on Windows, macOS or Linux. You also need a free
[Groq API key](https://console.groq.com/keys).

```
git clone https://github.com/Ga-lib/adda-ai
cd adda-ai
uv run start.py
```

The first time, it asks for your key and an access code, builds the web app and opens it in
your browser. After that, `uv run start.py` just starts it. To update, run `git pull` first.

Your answers are kept in the file `.env`. Change the model, provider or access code there.

This way Adda opens only on the same computer. For your phone, use Codespaces.

## Run in GitHub Codespaces, for computer and phone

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

## Privacy

Your history, your files' text and your memories are stored where Adda runs. These go to the
model provider you choose:

- each question, with recent messages from the same chat
- the matching passages, when your question seems to be about your files
- the facts you asked Adda to remember, with every question until you remove them
- the recording, when you talk. Adda does not keep it.

Removing a file deletes its text and its citations. Some browser voices work online, so the
browser's maker may receive the text they read.

Everything except the login page needs your access code. Even so, keep the port private.

## Using Adda

### Files

Adda reads PDF, .txt and .md files up to 20 MB and finds passages by their words. It searches
by itself when a question seems to need your files. Turn on **Answer from my files** to make
it use only them; sums and memory are off while it is on.

Scanned PDFs have no text, so they cannot be read yet. A question in English about a Bangla
file can miss, so ask in the language of the file.

### Tools

- **Sums** are worked out exactly by a calculator, not guessed by the model.
- **Memory:** ask Adda to remember something and it is used in later chats. See or forget
  each fact under **Memory** in the chat list. Text inside your files cannot add memories.
- **Python:** press **Run** under a Python program in a reply. It runs in your browser, has no
  network access and is stopped after 10 seconds. Only Python's own modules are available.
  Python ([Pyodide](https://pyodide.org), MPL-2.0) is about 13 MB the first time.

### Voice

Press the microphone to talk and press it again to finish. Your words appear in the message
box, so you can correct them before sending. **Listen** reads a reply, and **Read aloud** reads
each new one.

**Bangla speech is experimental:** in the [benchmark](docs/benchmark.md), 71% of the words were
wrong, against 5% in English. Keep sentences short, and check the words before you send.

Replies use the voices of your device or browser. If there is no Bangla voice, Adda says so: on
a phone, add one in the text-to-speech settings. The microphone needs an https address, or
localhost.

### Free limits

Groq's free plan allows about 100 requests a day for the default model. A reply that uses a
tool takes two or three. When the limit is reached, Adda says how long to wait.

## Host a public demo

The `Dockerfile` runs Adda as a demo that anyone can open, without an access code. Set
`ADDA_LLM_KEY` where you host it. Each visitor gets a private copy with two sample files and a
few messages, and cannot add files. Chats are deleted when the visitor leaves, or after about an
hour. The limits are at the top of `backend/demo.py`.

Use this only for a demo. Your own chats belong in your own copy.

## How it works

| Part | Made with |
|---|---|
| Web app | React and TypeScript, built with Vite |
| Server | Python and FastAPI, streaming replies as they arrive |
| Storage | One SQLite file, with its built-in text search for finding passages |
| Python runner | Pyodide in a separate worker, without network access |
| Models | Qwen for answers and Whisper for speech, through the provider's API |

Passages from files are marked as information, not instructions. Once a reply has read a file,
it can no longer save memories, so a file cannot plant one.

## Test

```
uv run pytest
cd web
npx playwright install chromium
npm test
```

The tests use a fake provider, so they need no key. Start Adda once before `npm test`, because
it uses the built web app. The one live test runs only when `ADDA_LLM_KEY` is set.

On every change, GitHub also follows the commands above on clean Linux and Windows machines
(`tests/fresh_copy.py`).

## Licence

[MIT](LICENSE)
