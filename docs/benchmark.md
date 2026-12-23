# Benchmark

Measured on 22 and 23 December 2026 with the default models on Groq's free plan:
`qwen/qwen3.8-27b` for answers and `whisper-large-v3` for speech.

## Answers from files

Four PDFs were added: two in English and two in Bangla, 44 pages in all. Each of 20 questions
(10 in each language) has its answer on one known page. Four more questions have no answer in
the files.

| Check | Result |
|---|---|
| Right page among the five passages sent to the model | 20 of 20 (first in 18) |
| Answer has the right fact | 20 of 20 |
| Answer cites the right page | 20 of 20 |
| No answer in the files: Adda says so and cites nothing | 4 of 4 |

## Speed

For the 24 questions above, from a GitHub server. A home connection adds its own delay.

| | Middle value | Slowest |
|---|---|---|
| First words appear | 0.16 s | 5.7 s |
| Whole answer | 0.30 s | 5.9 s |

The slowest one is probably a pause the free plan asked for: Adda waits out short ones itself.

## Speech to text

20 recorded sentences from [FLEURS](https://huggingface.co/datasets/google/fleurs), 10 in each
language.

| Language | Words wrong | Letters wrong | Middle time |
|---|---|---|---|
| English | 5% | 3% | 0.3 s |
| Bangla | 71% | 33% | 1.0 s |

Bangla speech is experimental for this reason.

## What this does not show

- The test files are short and clean, and were written for this test together with the
  questions. Long, messy or badly copied PDFs will do worse.
- The questions were asked with **Answer from my files** on. Without it, the model decides
  when to search. Search matches words, so an English question about a Bangla file can miss.
- 24 questions and 20 recordings are few. One mistake would move a result by 5 to 25 points.
- Models and their speed change at the provider.

## Run it yourself

After the setup in the [README](../README.md), with your own key in `.env`:

```
uv run --env-file .env python tests/benchmark.py
```

It prints every answer, so you can judge them yourself. It uses 24 of the free plan's 100
requests a day and takes about four minutes. The speech test is not included.
