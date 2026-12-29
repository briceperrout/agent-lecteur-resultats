#!/usr/bin/env python3
"""Faux llama-server : mêmes adresses et mêmes réponses que le vrai, sans modèle. Le scénario est le contenu du « modèle »."""
import json
import math
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

args = dict(zip(sys.argv[1:], sys.argv[2:]))
scenario = open(args["-m"]).read().strip()
if scenario == "refuse de démarrer":
    sys.exit("error loading model")
open(args["-m"] + ".pid", "w").write(str(os.getpid()))


def jetons():
    for i, note in enumerate("43215"):
        yield from (("[" if i == 0 else ",") + '{"critere":"x","citation":"le \\"note\\":9 de', '","raison":"r","', "note", '":')
        yield note
        yield "}" if i < 4 else "}]"


class Faux(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, corps):
        b = json.dumps(corps).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self.rendre({"status": "ok"})

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/tokenize":
            return self.rendre({"tokens": q["content"].split()})
        if self.path == "/apply-template":
            effort = q["chat_template_kwargs"].get("reasoning_effort")
            assert effort == "low" or q["chat_template_kwargs"] == {"enable_thinking": False}
            debut = "<u>" if effort is None else "<u>Current date: 2031-05-06 "
            return self.rendre({"prompt": debut + q["messages"][0]["content"] + "</u>"})
        if q.get("grammar") == "root ::= brouillon":
            assert q["prompt"].endswith("</u><pense>")
            assert q["stop"] == ["<fin>"] and q["n_predict"] == 50 and q["cache_prompt"] is False and "Current date: 2027-01-01 " in q["prompt"]
            return self.rendre({"content": "je pense", "stop_type": "limit" if scenario == "pense trop" else "word", "truncated": False})
        if q.get("grammar") == "root ::= relecture":
            assert q["prompt"].startswith("<u>") and q["temperature"] == 0 and q["cache_prompt"] is False
            return self.rendre({"content": "relue", "stop_type": "limit" if scenario == "coupe" else "eos", "truncated": False})
        if "Current date" in q["prompt"]:
            assert q["prompt"].endswith("</u><pense>je pense<fin><final>") and q["cache_prompt"] is True
            q["cache_prompt"] = False
        assert q["prompt"].startswith("<u>") and q["cache_prompt"] is False and q["temperature"] == 0 and q["n_probs"] == 20
        if scenario == "meurt":
            os._exit(1)
        suite = [{"token": t, "top_logprobs": [
            {"token": t, "logprob": math.log(0.5)}, {"token": "0", "logprob": math.log(0.3)}, {"token": "3", "logprob": math.log(0.1)},
            {"token": " 5", "logprob": math.log(0.05)}]} for t in jetons()]
        self.rendre({"content": "".join(jetons()), "completion_probabilities": suite, "truncated": False,
                     "stop_type": "limit" if scenario == "coupe" else "eos"})


HTTPServer(("127.0.0.1", int(args["--port"])), Faux).serve_forever()
