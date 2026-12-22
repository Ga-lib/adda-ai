"""A stand-in model provider for the browser tests. Run: python tests/fake_provider.py"""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BANGLA = "অবশ্যই! এক কাপ চা নিয়ে বসুন। বৃষ্টির দিনে **খিচুড়ি** আর বেগুন ভাজা দারুণ জমে।"
ENGLISH = """Here is a simple plan:

1. Soak the lentils for 20 minutes.
2. Fry onion, ginger and turmeric.
3. Add rice, lentils and hot water.

| Item | Amount |
|---|---|
| Rice | 2 cups |
| Lentils | 1 cup |

Run `timer 25` or read [a recipe](https://example.com/khichuri).

![tracker](https://example.com/pixel.png)
"""


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        data = self.rfile.read(int(self.headers["content-length"]))
        if self.path.endswith("/audio/transcriptions"):
            time.sleep(0.5)
            self.send_response(200 if len(data) > 2000 else 400)
            self.end_headers()
            heard = {"text": "বৃষ্টির দিনে কী রান্না করা যায়?", "language": "Bengali"}
            self.wfile.write(json.dumps(heard).encode())
            return
        body = json.loads(data)
        question = body["messages"][-1]["content"]
        if "limit" in question:
            self.send_response(429)
            self.send_header("retry-after", "7")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        if question.startswith("Passages from my files"):
            words, pause = ["It ", "costs ", "12 ", "taka ", "a page ", "[1]."], 0.02
        elif "slow" in question:
            words, pause = ["word "] * 200, 0.1
        else:
            text = BANGLA if any("\u0980" <= c <= "\u09ff" for c in question) else ENGLISH
            words, pause = text.split(" "), 0.02
            words = [w + " " for w in words]
        try:
            time.sleep(0.8)
            for word in words:
                chunk = {"choices": [{"delta": {"content": word}}]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                self.wfile.flush()
                time.sleep(pause)
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass  # the reader pressed Stop

    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8099), Handler).serve_forever()
