import json
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from test_chat import chat, client, delta, provider, sse  # noqa: F401

from backend import files, main

FILES = Path(__file__).parent / "files"
PAGES = json.loads((FILES / "pages.json").read_text("utf-8"))
QUESTIONS = json.loads((FILES.parent / "questions.json").read_text("utf-8"))


def upload(client, name, data=None):
    data = (FILES / name).read_bytes() if data is None else data
    return client.post("/api/documents", files={"file": (name, data)})


def ask(client, message, conversation_id=None):
    body = {"message": message, "conversation_id": conversation_id, "use_files": True}
    response = client.post("/api/chat", json=body)
    return [json.loads(line[6:]) for line in response.text.split("\n\n") if line]


@pytest.mark.parametrize("name", PAGES)
def test_pdf_words_are_read_from_the_right_page(name):
    pages = files.read_pdf((FILES / name).read_bytes())
    assert [number for number, _ in pages] == list(range(1, len(PAGES[name]) + 1))
    found = total = 0
    for (_, text), original in zip(pages, PAGES[name], strict=True):
        have = set(re.findall(r"[^\s.,।?!()]+", files.normal(text)))
        want = set(re.findall(r"[^\s.,।?!()]+", files.normal(original)))
        found, total = found + len(want & have), total + len(want)
    print(name, found, "of", total, "words")
    assert found / total > 0.95


def test_the_right_page_is_in_the_top_five(tmp_path):
    path = tmp_path / "adda.db"
    for name in PAGES:
        files.add(path, name, (FILES / name).read_bytes())
    missed, first = [], 0
    for question, name, page in QUESTIONS:
        hits = files.search(path, [{"role": "user", "content": question}])
        places = [(hit["name"], hit["page"]) for hit in hits]
        first += places[:1] == [(name, page)]
        if (name, page) not in places:
            missed.append((question, places))
    print(f"top five: {len(QUESTIONS) - len(missed)} of {len(QUESTIONS)}, first: {first}", missed)
    assert len(QUESTIONS) == 20 and len(missed) <= 4, missed


def test_an_answer_cites_pages_and_is_saved(client, provider):
    assert upload(client, "library-handbook.pdf").json()["pages"] == 12
    provider.reply = httpx.Response(200, content=sse(delta("12 taka [1]"), delta(" and [9].")))
    events = ask(client, "How much is a colour print?")
    sent = provider.sent()[-1]["content"]
    assert "12 taka in colour" in sent and "Question: How much is a colour print?" in sent
    [source] = next(e["sources"] for e in events if "sources" in e)
    assert (source["number"], source["name"], source["page"]) == (1, "library-handbook.pdf", 8)
    assert events[-1] == {"done": True}
    saved = client.get(f"/api/conversations/{events[0]['conversation_id']}").json()
    assert saved[0]["content"] == "How much is a colour print?"
    assert saved[1]["sources"][0]["page"] == 8
    assert "sources" not in saved[0]


@pytest.mark.parametrize(
    "question",
    [
        "What is the capital of Australia?",
        "৩৪৫০ টাকার ১৭ শতাংশ কত?",
        "Write a very short Python program that prints the 7 times table. Only the code.",
        "Remember that I borrow library books for my sister.",
    ],
)
def test_files_are_not_sent_with_other_questions(client, provider, question):
    for name in PAGES:
        upload(client, name)
    chat(client, question)
    assert provider.sent()[-1]["content"] == question


def test_most_questions_about_the_files_are_noticed(tmp_path):
    path = tmp_path / "adda.db"
    for name in PAGES:
        files.add(path, name, (FILES / name).read_bytes())
    missed = [question for question, *_ in QUESTIONS if not files.fits(path, question)]
    print(f"noticed: {len(QUESTIONS) - len(missed)} of {len(QUESTIONS)}", missed)
    assert len(missed) <= 5, missed


@pytest.mark.parametrize(("question", "answer"), [("zebra", "nothing"), ("জিরাফ", "পাইনি")])
def test_nothing_found_is_said_without_asking_the_model(client, provider, question, answer):
    upload(client, "library-handbook.pdf")
    events = ask(client, question)
    assert answer in events[1]["delta"] and events[-1] == {"done": True}
    assert provider.requests == []


def test_a_short_follow_up_uses_the_question_before(client, provider):
    upload(client, "roof-garden.pdf")
    first = ask(client, "How often should I water pots?")[0]["conversation_id"]
    ask(client, "And in winter?", first)
    assert "every second day" in provider.sent()[-1]["content"]


def test_removing_a_file_removes_its_text_and_citations(client, provider):
    document = upload(client, "library-handbook.pdf").json()["id"]
    provider.reply = httpx.Response(200, content=sse(delta("12 taka [1].")))
    chat_id = ask(client, "colour print price")[0]["conversation_id"]
    assert client.delete(f"/api/documents/{document}").status_code == 204
    assert client.get("/api/documents").json() == []
    assert "sources" not in client.get(f"/api/conversations/{chat_id}").json()[1]
    assert "nothing" in ask(client, "colour print price")[1]["delta"]
    assert client.delete(f"/api/documents/{document}").status_code == 404


def test_text_files_work_without_pages(client):
    text = "আমার লকারের নম্বর ৪৭।".encode()
    assert upload(client, "C:\\notes\\নোট.txt", text).json()["name"] == "নোট.txt"
    path = main.config.load().db
    [hit] = files.search(path, [{"role": "user", "content": "লকার নম্বর 47?"}])
    assert hit["page"] is None and "৪৭" in hit["text"]


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        ("photo.png", b"x", "PDF and text"),
        ("broken.pdf", b"%PDF-1.7 nope", "damaged"),
        ("empty.txt", b"  \n", "empty"),
        ("old.txt", b"caf\xe9", "UTF-8"),
    ],
)
def test_unusable_files_are_explained(client, name, data, expected):
    response = upload(client, name, data)
    assert response.status_code == 422 and expected in response.json()["detail"]
    assert client.get("/api/documents").json() == []


def test_large_files_are_refused(client, monkeypatch):
    monkeypatch.setattr(files, "MAX_BYTES", 100)
    assert upload(client, "a.txt", b"a" * 101).status_code == 413
    assert upload(client, "a.txt", b"a" * 20_000).status_code == 413


def test_long_pages_are_split_with_nothing_lost():
    text = " ".join(f"Sentence number {n} is here." for n in range(200)) + " " + "x" * 2000
    passages = files.split(text)
    assert all(len(p) <= files.PASSAGE_CHARS for p in passages)
    assert all(f"number {n} is" in " ".join(passages) for n in range(200))
    assert sum(p.count("x") for p in passages) >= 2000


def test_files_need_the_code(client):
    stranger = TestClient(main.app)
    assert upload(stranger, "a.txt", b"hi").status_code == 401
    assert stranger.get("/api/documents").status_code == 401
    assert stranger.delete("/api/documents/1").status_code == 401
