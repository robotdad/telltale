"""Small Ollama adapter for a local research run."""

import json
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener


class Ollama:
    def __init__(self, endpoint, model):
        url = urlsplit(endpoint)
        if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Use an HTTP loopback Ollama endpoint.")
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.opener = build_opener(ProxyHandler({}))
        with self.opener.open(self.endpoint + "/api/tags", timeout=10) as response:
            models = json.load(response)["models"]
        self.digest = next(item["digest"] for item in models if item["name"] == model or item["model"] == model)

    def generate(self, prompt, seed, budget, *, json_output=False):
        options = {"seed": seed, "num_predict": budget, "temperature": 0.7, "num_ctx": 4096}
        body = {"model": self.model, "prompt": prompt, "stream": False, "options": options}
        if json_output:
            body["format"] = "json"
        request = Request(self.endpoint + "/api/generate", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with self.opener.open(request, timeout=300) as response:
            result = json.load(response)
        return {
            "text": result["response"].strip(), "prompt": prompt, "model": self.model,
            "digest": self.digest, "options": options, "finish": result.get("done_reason"),
            "prompt_tokens": result.get("prompt_eval_count"),
            "generated_tokens": result.get("eval_count"),
            "duration_ns": result.get("total_duration"),
        }
