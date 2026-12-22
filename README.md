# Adda

A personal AI assistant for chat in Bangla and English. It keeps your chat history
in its own database. The model runs behind an OpenAI-style API, so the provider can
be changed in the settings.

Early work: the chat API is here, the web app is not yet.

## Privacy

History is stored where Adda runs. Each question, with recent messages from the same
chat, is sent to the model provider you choose.

There is no login yet. Keep the server on your own machine, or keep its port private.

## Run

Needs [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env`, add your API key, then:

```
uv run --env-file .env uvicorn backend.main:app
```

In GitHub Codespaces, save the key as a Codespaces secret named `ADDA_LLM_KEY` and
leave out `--env-file .env`.

Open http://127.0.0.1:8000/docs to try the API.

| Request | Result |
|---|---|
| `POST /api/chat` | sends a message, streams the reply |
| `GET /api/conversations` | lists chats |
| `GET /api/conversations/{id}` | shows one chat |

## Test

```
uv run pytest
```

The tests use a fake provider. The one live test runs only when `ADDA_LLM_KEY` is set.
