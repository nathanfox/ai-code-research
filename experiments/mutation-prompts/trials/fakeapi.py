#!/usr/bin/env python3
"""A stand-in for the Claude API on localhost, so the real `claude` program can be tested without a model.

    with serve(rounds) as (url, seen): run claude with ANTHROPIC_BASE_URL=url and any ANTHROPIC_API_KEY

rounds is a list of rounds, each a list of (tool name, input). Every request gets the next one as a tool call, and "Done." at the end of the
round. After the last round, every answer is "Done.". tokens is the output reported for each answer, which decides what it costs.
grow: each answer reports a prompt this many tokens longer than the one before, until claude asks for a summary of the conversation."""
import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@contextlib.contextmanager
def serve(rounds, tokens=5, grow=0):
    seen, state = {"requests": []}, {"results": set(), "round": 0, "size": 0}
    starts = [sum(map(len, rounds[:i])) for i in range(len(rounds) + 1)]
    steps = [s for r in rounds for s in r]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.send_error(404)

        def do_HEAD(self):
            self.send_response(200)
            self.end_headers()

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
            if not self.path.split("?")[0].endswith("/v1/messages"):
                return self.send_error(404)
            seen["requests"].append({"model": body.get("model"), "effort": (body.get("output_config") or {}).get("effort"),
                                     "tools": [t.get("name") for t in body.get("tools") or []], "system": json.dumps(body.get("system")),
                                     "messages": json.dumps(body.get("messages"))})
            summary = "Tool calls will be rejected" in json.dumps((body.get("messages") or [])[-2:])  # from Claude Code's request for a summary
            seen["requests"][-1] |= {"summary": summary, "size": state["size"]}
            # After the first request, claude may send only the new messages, so count the results across requests.
            fresh = {c["tool_use_id"] for m in body.get("messages") or [] if isinstance(m.get("content"), list) for c in m["content"] if c.get("type") == "tool_result"} - state["results"]
            state["results"] |= fresh
            done, r = len(state["results"]), state["round"]
            if summary:
                block, delta, stop = {"type": "text", "text": ""}, {"type": "text_delta", "text": "<summary>What happened so far.</summary>"}, "end_turn"
            elif body.get("tools") and r < len(rounds) and done < starts[r + 1]:
                name, given = steps[done]
                block, delta, stop = ({"type": "tool_use", "id": f"toolu_{done:04d}", "name": name, "input": {}},
                                      {"type": "input_json_delta", "partial_json": json.dumps(given)}, "tool_use")
            else:
                if body.get("tools"):
                    state["round"] += 1
                block, delta, stop = {"type": "text", "text": ""}, {"type": "text_delta", "text": "Done."}, "end_turn"
            message = {"id": f"msg_{len(seen['requests']):04d}", "type": "message", "role": "assistant", "model": body.get("model"), "content": [],
                       "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 1} | ({"cache_read_input_tokens": state["size"], "cache_creation_input_tokens": 0} if grow else {})}
            state["size"] = 5000 if summary else state["size"] + grow
            if not body.get("stream"):
                block = block | ({"input": steps[done][1]} if stop == "tool_use" else {"text": "Done."})
                data = json.dumps(message | {"content": [block], "stop_reason": stop}).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.end_headers()
                return self.wfile.write(data)
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            for e in ({"type": "message_start", "message": message},
                      {"type": "content_block_start", "index": 0, "content_block": block},
                      {"type": "content_block_delta", "index": 0, "delta": delta},
                      {"type": "content_block_stop", "index": 0},
                      {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": tokens}},
                      {"type": "message_stop"}):
                self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", seen
    finally:
        server.shutdown()
