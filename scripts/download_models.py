"""Download the optional local NLP models into the Hugging Face cache.

The application runs without these models (stylometric fallback), but the
neural detector and MiniLM semantic encoder give substantially better results.
Run once with network access:  python scripts/download_models.py
"""
from __future__ import annotations

import sys


def main() -> int:
    try:
        from transformers import AutoTokenizer, AutoModelForSequenceClassification, AutoModel
    except Exception as exc:  # pragma: no cover - optional dependency
        print(f"transformers is not available: {exc}")
        return 1

    models = [
        ("Hello-SimpleAI/chatgpt-detector-roberta", AutoModelForSequenceClassification),
        ("sentence-transformers/paraphrase-MiniLM-L3-v2", AutoModel),
    ]
    ok = True
    for name, cls in models:
        try:
            print(f"Downloading {name} ...", flush=True)
            AutoTokenizer.from_pretrained(name)
            cls.from_pretrained(name)
            print(f"OK {name}", flush=True)
        except Exception as exc:  # pragma: no cover
            ok = False
            print(f"FAILED {name}: {exc}", flush=True)
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
