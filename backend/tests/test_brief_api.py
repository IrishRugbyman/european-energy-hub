"""The real SDK client of the brief against a local server: what it sends, and what it accepts back."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from analytics import brief_writer as w


@pytest.fixture
def api(monkeypatch):
    """A server on a free port that records request bodies and answers ``state["reply"]``."""
    state: dict = {"sent": [], "reply": {}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            state["sent"].append((self.path, json.loads(body)))
            out = json.dumps(state["reply"]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    yield state
    server.shutdown()
    server.server_close()


def message(stop_reason: str, content: list[dict]) -> dict:
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": w.MODEL,
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 900, "output_tokens": 250},
    }  # fmt: skip


def test_claude_reads_the_text_after_a_thinking_block_and_the_token_counts(api):
    api["reply"] = message(
        "end_turn",
        [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": "{}"}],
    )
    answer = w.claude("test-key")([{"role": "user", "content": "facts"}])
    assert answer == w.Answer("{}", 900, 250)
    ((path, body),) = api["sent"]
    assert path == "/v1/messages"
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"]["format"]["type"] == "json_schema"
    # Haiku 5.5 answers 400 to sampling parameters and has no server-side fallback.
    assert not {"temperature", "top_p", "top_k", "fallbacks"} & set(body)


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_claude_raises_on_a_reply_that_is_not_a_full_answer(api, reason):
    api["reply"] = message(reason, [{"type": "text", "text": '{"headline"'}])
    with pytest.raises(RuntimeError, match=reason):
        w.claude("test-key")([{"role": "user", "content": "facts"}])
