"""Optional local transformer models with graceful degradation."""
from __future__ import annotations

import threading
from typing import Any

from ..config import settings


def _load_pretrained(factory: Any, name: str, **kwargs: Any) -> Any:
    """Load a cached model without network calls, then allow a download.

    Hugging Face does a metadata lookup on the hub even when the weights are
    cached. On a slow or offline network that lookup can hang model warm-up for
    minutes. Try the local cache first; only reach the network when the model is
    genuinely missing.
    """
    try:
        return factory.from_pretrained(name, local_files_only=True, **kwargs)
    except Exception:
        return factory.from_pretrained(name, **kwargs)


class ModelUnavailable(RuntimeError):
    pass


class NeuralDetector:
    """Lazy singleton around the HC3-trained RoBERTa detector."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._load_lock = threading.Lock()
        self._tokenizer: Any = None
        self._model: Any = None
        self._torch: Any = None
        self._ai_index: int = 1
        self.status: str = "unloaded"
        self.error: str | None = None
        self.model_name = settings.detector_model

    @property
    def available(self) -> bool:
        return self.status == "ready"

    def load(self) -> bool:
        if self.status == "ready":
            return True
        if not settings.enable_neural_detector:
            self.status = "disabled"
            self.error = "Neural detector disabled by configuration."
            return False
        with self._load_lock:
            if self.status == "ready":
                return True
            self.status = "loading"
            try:
                import torch
                from transformers import AutoModelForSequenceClassification, AutoTokenizer

                torch.set_num_threads(max(1, min(4, (torch.get_num_threads() or 4))))
                tokenizer = _load_pretrained(AutoTokenizer, self.model_name)
                model = _load_pretrained(AutoModelForSequenceClassification, self.model_name)
                model.eval()
                id2label = getattr(model.config, "id2label", {}) or {}
                ai_index = 1
                for idx, label in id2label.items():
                    if str(label).lower() in {"chatgpt", "ai", "machine", "generated", "fake"}:
                        ai_index = int(idx)
                        break
                self._torch = torch
                self._tokenizer = tokenizer
                self._model = model
                self._ai_index = ai_index
                self.status = "ready"
                self.error = None
                return True
            except Exception as exc:  # pragma: no cover - depends on local cache
                self.status = "unavailable"
                self.error = str(exc)[:500]
                self._model = None
                self._tokenizer = None
                return False

    def warmup(self) -> None:
        """Load in a background thread so the first request is not blocked."""
        def run() -> None:
            self.load()
            if self.available:
                try:
                    self.score_texts(["This is a short warm-up sentence for the detector."])
                except Exception:
                    pass

        thread = threading.Thread(target=run, name="neural-detector-warmup", daemon=True)
        thread.start()

    def score_texts(self, texts: list[str], batch_size: int = 8, max_length: int = 512) -> list[float]:
        """Return P(AI) for each text."""
        if not texts:
            return []
        if not self.load():
            raise ModelUnavailable(self.error or "Neural detector unavailable.")
        assert self._torch is not None and self._tokenizer is not None and self._model is not None
        torch = self._torch
        probs: list[float] = []
        with self._lock:
            with torch.inference_mode():
                for i in range(0, len(texts), batch_size):
                    batch = [t if t.strip() else " " for t in texts[i:i + batch_size]]
                    enc = self._tokenizer(
                        batch,
                        padding=True,
                        truncation=True,
                        max_length=max_length,
                        return_tensors="pt",
                    )
                    logits = self._model(**enc).logits
                    if logits.shape[-1] == 1:
                        values = torch.sigmoid(logits[:, 0]).tolist()
                    else:
                        values = torch.softmax(logits, dim=-1)[:, self._ai_index].tolist()
                    probs.extend(float(v) for v in values)
        return probs

    def info(self) -> dict[str, Any]:
        return {
            "name": self.model_name,
            "status": self.status,
            "available": self.available,
            "error": self.error,
            "local": True,
            "labels": {"0": "Human", "1": "ChatGPT"},
            "limitations": (
                "HC3-trained English RoBERTa classifier. Strongest on ChatGPT-era "
                "question/answer prose; performance on other genres, newer models, "
                "and non-English text is unverified. Output is a model estimate, "
                "not proof of authorship."
            ),
        }


class EmbeddingEngine:
    """MiniLM sentence embeddings for semantic similarity (optional)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._load_lock = threading.Lock()
        self._tokenizer: Any = None
        self._model: Any = None
        self._torch: Any = None
        self.status = "unloaded"
        self.error: str | None = None
        self.model_name = settings.embedding_model

    @property
    def available(self) -> bool:
        return self.status == "ready"

    def load(self) -> bool:
        if self.status == "ready":
            return True
        if not settings.enable_embeddings:
            self.status = "disabled"
            return False
        with self._load_lock:
            if self.status == "ready":
                return True
            self.status = "loading"
            try:
                import torch
                from transformers import AutoModel, AutoTokenizer

                tokenizer = _load_pretrained(AutoTokenizer, self.model_name)
                model = _load_pretrained(AutoModel, self.model_name)
                model.eval()
                self._torch = torch
                self._tokenizer = tokenizer
                self._model = model
                self.status = "ready"
                self.error = None
                return True
            except Exception as exc:  # pragma: no cover
                self.status = "unavailable"
                self.error = str(exc)[:500]
                return False

    def warmup(self) -> None:
        def run() -> None:
            self.load()
            if self.available:
                try:
                    self.encode(["warm up"])
                except Exception:
                    pass

        threading.Thread(target=run, name="embedding-warmup", daemon=True).start()

    def encode(self, texts: list[str], batch_size: int = 16, max_length: int = 256) -> list[list[float]]:
        if not texts:
            return []
        if not self.load():
            raise ModelUnavailable(self.error or "Embedding model unavailable.")
        assert self._torch is not None and self._tokenizer is not None and self._model is not None
        torch = self._torch
        out: list[list[float]] = []
        with self._lock:
            with torch.inference_mode():
                for i in range(0, len(texts), batch_size):
                    batch = [t if t.strip() else " " for t in texts[i:i + batch_size]]
                    enc = self._tokenizer(
                        batch, padding=True, truncation=True, max_length=max_length, return_tensors="pt"
                    )
                    hidden = self._model(**enc).last_hidden_state
                    mask = enc["attention_mask"].unsqueeze(-1).float()
                    summed = (hidden * mask).sum(dim=1)
                    counts = mask.sum(dim=1).clamp(min=1e-6)
                    vectors = summed / counts
                    vectors = torch.nn.functional.normalize(vectors, p=2, dim=1)
                    out.extend([[float(x) for x in row] for row in vectors.tolist()])
        return out

    def similarity(self, a: str, b: str) -> float:
        vecs = self.encode([a, b])
        if len(vecs) != 2:
            return 0.0
        return max(0.0, min(1.0, sum(x * y for x, y in zip(vecs[0], vecs[1]))))

    def info(self) -> dict[str, Any]:
        return {
            "name": self.model_name,
            "status": self.status,
            "available": self.available,
            "error": self.error,
            "local": True,
            "limitations": "MiniLM embeddings are a semantic proxy, not entailment verification.",
        }


neural = NeuralDetector()
embeddings = EmbeddingEngine()


def warmup_models() -> None:
    """Load both models sequentially in one background thread.

    Loading torch/transformers concurrently in two threads can stall on
    Windows (DLL and file-lock contention), so keep the order deterministic.
    """
    def run() -> None:
        neural.load()
        if neural.available:
            try:
                neural.score_texts(["This is a short warm-up sentence for the detector."])
            except Exception:
                pass
        embeddings.load()
        if embeddings.available:
            try:
                embeddings.encode(["warm up"])
            except Exception:
                pass

    threading.Thread(target=run, name="model-warmup", daemon=True).start()


def cosine_vec(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    return max(0.0, min(1.0, sum(x * y for x, y in zip(a, b))))
