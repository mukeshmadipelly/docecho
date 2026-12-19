"""Only installed model names from these two loopback servers are accepted."""
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np

HOSTS = {"Ollama": "http://127.0.0.1:11434", "LM Studio": "http://127.0.0.1:1234"}


class ModelError(Exception):
    pass


class LocalModels:
    def __init__(self, parallel=1):
        self.client = httpx.Client(trust_env=False, follow_redirects=False, timeout=120)
        self.slots = threading.BoundedSemaphore(parallel)
        self.warming = threading.Lock()

    def available(self, provider):
        base = HOSTS[provider]
        try:
            ollama = provider == "Ollama"
            res = self.client.get(base + ("/api/tags" if ollama else "/v1/models"), timeout=2)
            items = res.raise_for_status().json()["models" if ollama else "data"]
            names = [item["name" if ollama else "id"] for item in items
                     if not item.get("remote_host") and not item.get("remote_model")]
            return [name for name in names if name and not re.search(r"cloud|https?://", name, re.I)]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def discover(self):
        with ThreadPoolExecutor(2) as pool:
            return dict(zip(HOSTS, pool.map(self.available, HOSTS)))

    def check(self, key):
        provider, _, name = key.partition("/")
        if provider not in HOSTS or name not in (self.available(provider) or []):
            raise ModelError("Local model unavailable. Start the server, then refresh Models.")

    def request(self, key, chat, payload):
        provider, _, model = key.partition("/")
        ollama = provider == "Ollama"
        path = ("/api/chat" if chat else "/api/embed") if ollama else (
            "/v1/chat/completions" if chat else "/v1/embeddings")
        try:
            with self.slots:
                r = self.client.post(HOSTS[provider] + path, json={"model": model, **payload})
                return r.raise_for_status().json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelError(f"{provider} could not run {model}. Check the model type and context size.") from exc

    def preload(self, key, context):
        if not key.startswith("Ollama/"):
            raise ModelError("Preloading is only available for Ollama.")
        if not self.warming.acquire(blocking=False):
            return False
        try:
            self.check(key)
            result = self.request(key, True, {"messages":[], "stream":False, "keep_alive":"5m",
                                             "options":{"num_ctx":context}})
            if result.get("done") is not True:
                raise ModelError("Ollama did not finish loading the model.")
            return True
        finally:
            self.warming.release()

    def complete(self, key, system, prompt, limit=700, context=4096):
        payload = {"stream": False, "messages": [
            {"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        ollama = key.startswith("Ollama/")
        if ollama:
            payload["options"] = {"num_predict": limit, "num_ctx": context, "temperature": 0, "seed": 42}
            if key.lower().startswith("ollama/qwen3:"):
                payload["think"] = False
        else:
            payload.update(max_tokens=limit, temperature=0.1)
        res = self.request(key, True, payload)
        try:
            msg = res["message"] if ollama else res["choices"][0]["message"]
            answer = re.sub(r"<think>.*?</think>", "", msg["content"], flags=re.S).strip()
            if answer and "<think>" not in answer:
                return answer
        except (KeyError, IndexError, TypeError):
            pass
        raise ModelError("No answer returned. Check the chat model or disable reasoning mode.")

    def embed(self, key, texts):
        vectors = []
        for start in range(0, len(texts), 24):
            batch = texts[start:start+24]
            data = self.request(key, False, {"input": batch})
            try:
                rows = data["embeddings"] if key.startswith("Ollama/") else [
                    row["embedding"] for row in sorted(data["data"], key=lambda row: row["index"])]
                matrix = np.asarray(rows, dtype=np.float32)
                norms = np.linalg.norm(matrix, axis=1, keepdims=True)
                if len(rows) != len(batch) or not np.isfinite(matrix).all() or np.any(norms == 0):
                    raise ValueError
                vectors.extend(matrix / norms)
            except (ValueError, IndexError, TypeError, KeyError) as exc:
                raise ModelError("Invalid embeddings. Select a local embedding model.") from exc
        return vectors
