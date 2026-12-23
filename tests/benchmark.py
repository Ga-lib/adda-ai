"""Measures answers from files with the real provider. Uses 24 requests and takes about
four minutes, because free plans allow only a few thousand tokens a minute.

Run: uv run --env-file .env python tests/benchmark.py
"""

import json
import os
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["ADDA_DB"] = str(Path(tempfile.mkdtemp()) / "adda.db")

from fastapi.testclient import TestClient  # noqa: E402

from backend import auth, config, files, main  # noqa: E402

FILES = ROOT / "tests" / "files"
PAUSE = 10
# What a right answer has to contain, in the order of questions.json.
FACTS = [
    "200", "three|3", "150", "phone|desk", "closed|not open", "12", "twice|two times|double",
    "compost.*coco|coco.*compost", "soap", "October", "৩৫০০|3500", "তিন|৩", "আট|৮",
    "লিফট.*পাখা", "৫০০০|5000", "মাঠ", "বারো|১২", "টক দই|আঁচে", "সেদ্ধ", "দুই|২",
]  # fmt: skip
NOT_IN_FILES = [
    "What is the phone number of the library?",
    "How much does a grafted lemon tree cost?",
    "লিফট কোন কোম্পানি বানিয়েছে?",
    "বিরিয়ানি রান্না করতে কতক্ষণ লাগে?",
]
first_words: list[float] = []
answer_from_provider = main.stream_reply


async def timed(*args, **options):
    start, waiting = time.perf_counter(), True
    async for piece in answer_from_provider(*args, **options):
        if waiting:
            first_words.append(time.perf_counter() - start)
            waiting = False
        yield piece


def ask(client: TestClient, question: str) -> tuple[str, list[tuple[str, int]], float]:
    for _ in range(3):
        start = time.perf_counter()
        response = client.post("/api/chat", json={"message": question, "use_files": True})
        taken = time.perf_counter() - start
        events = [json.loads(part[6:]) for part in response.text.split("\n\n") if part]
        if "error" not in events[-1]:
            break
        print(events[-1]["error"])
        time.sleep(30)
    else:
        sys.exit("The provider did not answer.")
    time.sleep(PAUSE)
    text = "".join(event.get("delta", "") for event in events)
    pages = [(s["name"], s["page"]) for event in events for s in event.get("sources", [])]
    return text, pages, taken


def run() -> None:
    main.stream_reply = timed
    client = TestClient(main.app, cookies={auth.COOKIE: auth.session_token()})
    for path in sorted(FILES.glob("*.pdf")):
        upload = {"file": (path.name, path.read_bytes())}
        assert client.post("/api/documents", files=upload).status_code == 201
    questions = json.loads((ROOT / "tests" / "questions.json").read_text(encoding="utf-8"))
    settings = config.load()
    found = first = right = cited = refused = 0
    times = []
    for (question, name, page), fact in zip(questions, FACTS, strict=True):
        results = files.search(settings.db, [{"role": "user", "content": question}])
        places = [(p["name"], p["page"]) for p in results]
        found += (name, page) in places
        first += places[:1] == [(name, page)]
        text, pages, taken = ask(client, question)
        times.append(taken)
        fact_there = bool(re.search(fact, text, re.S | re.I))
        right += fact_there
        cited += (name, page) in pages
        marks = ("fact" if fact_there else "NO FACT", "page" if (name, page) in pages else "NO PAGE")
        print(f"{question} | {' '.join(text.split())} | {pages} | {marks}", flush=True)
    for question in NOT_IN_FILES:
        text, pages, _ = ask(client, question)
        refused += not pages
        print(f"{question} | {' '.join(text.split())} | {pages}", flush=True)
    total = len(questions)
    print(f"""
Model {settings.model}
Right page among the five passages sent: {found}/{total}, first: {first}/{total}
Answer has the right fact: {right}/{total}
Answer cites the right page: {cited}/{total}
Not in the files, nothing cited: {refused}/{len(NOT_IN_FILES)}
First words, middle value: {statistics.median(first_words):.2f} s, slowest {max(first_words):.2f} s
Whole answer, middle value: {statistics.median(times):.2f} s, slowest {max(times):.2f} s""")


run()
