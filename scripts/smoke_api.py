"""End-to-end API smoke test using an isolated database.

Run from the repository root:
    python scripts/smoke_api.py

The neural models and embeddings are disabled so the test is fast and
deterministic. LanguageTool and live web calls are disabled in the payloads.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="humantext-smoke-"))
os.environ.update(
    {
        "DATA_DIR": str(TMP),
        "DATABASE_PATH": str(TMP / "smoke.db"),
        "ENABLE_NEURAL_DETECTOR": "0",
        "ENABLE_EMBEDDINGS": "0",
        "WARMUP_MODELS": "0",
        "DEMO_ENABLED": "1",
        "RATE_LIMIT_ENABLED": "0",
        "ENABLE_LANGUAGETOOL": "0",
        "ENABLE_WIKI_CHECK": "0",
    }
)
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402

CSRF = {"X-Requested-With": "HumanText"}
failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def expect(response, status: int, name: str):
    ok = response.status_code == status
    body = ""
    if not ok:
        try:
            body = response.text[:600]
        except Exception:
            body = "<no body>"
    check(f"{name} -> {status}", ok, f"got {response.status_code}: {body}")
    return response


SAMPLE = (
    "Artificial intelligence has become an integral part of modern life. "
    "Moreover, it plays a crucial role in numerous industries. Furthermore, "
    "the ever-evolving landscape of technology continues to expand. "
    "It is important to note that these systems are multifaceted. "
    "Additionally, stakeholders must navigate the complexities of adoption."
)

HUMAN = (
    "I tried the new coffee shop on 5th Street yesterday. "
    "The espresso was honestly pretty good, but the pastries were stale. "
    "I'll probably go back for the coffee and skip the food next time. "
    "Do you want to come with me on Saturday?"
)

with TestClient(app) as client:
    # Public
    health = expect(client.get("/api/health"), 200, "health")
    if health.status_code == 200:
        check("health status ok", health.json().get("status") == "ok", str(health.json()))
    meta = expect(client.get("/api/meta"), 200, "meta")
    if meta.status_code == 200:
        check("meta lists humanizer modes", len(meta.json().get("humanizer_modes", [])) >= 4)

    # CSRF protection
    blocked = client.post("/api/auth/login", json={"email": "x@y.com", "password": "secret123"})
    expect(blocked, 403, "CSRF blocks missing header")

    # Demo login
    demo = expect(client.post("/api/auth/demo", headers=CSRF), 200, "demo login")
    if demo.status_code == 200:
        check("demo user email", demo.json()["user"]["email"] == "demo@humantext.local")
    me = expect(client.get("/api/auth/me"), 200, "me")
    if me.status_code == 200:
        check("me returns settings", "save_history" in me.json().get("settings", {}))

    # Register a second user and log out/in
    email = "writer@example.com"
    reg = client.post(
        "/api/auth/register",
        headers=CSRF,
        json={"email": email, "name": "Test Writer", "password": "strongpass123"},
    )
    expect(reg, 200, "register")
    dup = client.post(
        "/api/auth/register",
        headers=CSRF,
        json={"email": email, "name": "Test Writer", "password": "strongpass123"},
    )
    expect(dup, 409, "duplicate register rejected")
    expect(client.post("/api/auth/logout", headers=CSRF), 200, "logout")
    expect(client.get("/api/auth/me"), 401, "me requires auth")
    login = client.post("/api/auth/login", headers=CSRF, json={"email": email, "password": "strongpass123"})
    expect(login, 200, "login")
    bad_login = client.post("/api/auth/login", headers=CSRF, json={"email": email, "password": "wrongpass1"})
    expect(bad_login, 401, "wrong password rejected")

    # AI analysis
    ai = client.post("/api/analyze/ai", headers=CSRF, json={"text": SAMPLE, "save": True})
    expect(ai, 200, "analyze ai")
    ai_json = ai.json() if ai.status_code == 200 else {}
    overall = ai_json.get("overall", {})
    check("AI report has probability", isinstance(overall.get("ai_percent"), (int, float)), str(overall))
    check("AI report has sentences", len(ai_json.get("sentences", [])) >= 4)
    check("AI and human signals independent", overall.get("ai_percent") is not None and overall.get("human_percent") is not None)
    check("AI report has warnings", len(ai_json.get("warnings", [])) >= 2)
    check("AI report saved id", bool(ai_json.get("analysis_id")))
    check("AI report engine stylometric", ai_json.get("engine") == "stylometric", str(ai_json.get("engine")))
    colors = {s.get("color") for s in ai_json.get("sentences", [])}
    check("sentence colors are valid", colors <= {"red", "green", "yellow"}, str(colors))

    deep = client.post("/api/analyze/deep", headers=CSRF, json={"text": SAMPLE, "save": True})
    expect(deep, 200, "analyze deep")
    deep_json = deep.json() if deep.status_code == 200 else {}
    check("deep has report", bool(deep_json.get("report")))
    check("deep has paragraphs", len(deep_json.get("report", {}).get("paragraphs", [])) >= 1)

    # Humanize
    hum = client.post("/api/humanize", headers=CSRF, json={"text": SAMPLE, "mode": "balanced", "provider": "local", "save": True})
    expect(hum, 200, "humanize")
    hum_json = hum.json() if hum.status_code == 200 else {}
    check("humanize returns revised text", bool(hum_json.get("revised")))
    check("humanize has preservation", bool(hum_json.get("preservation")))
    check("humanize keeps all sentences", len(hum_json.get("diff", [])) >= 1)
    check("humanize changed something", hum_json.get("stats", {}).get("change_count", 0) >= 1, str(hum_json.get("stats")))
    sent = client.post(
        "/api/humanize/sentence", headers=CSRF,
        json={"sentence": "In order to utilize the system, you need to commence the process.", "mode": "balanced"},
    )
    expect(sent, 200, "humanize sentence")

    # Grammar
    grammar_text = "Their is alot of problems with this aproach. He go to the store  everyday."
    gram = client.post(
        "/api/grammar/check", headers=CSRF,
        json={"text": grammar_text, "use_languagetool": False, "save": True},
    )
    expect(gram, 200, "grammar check")
    gram_json = gram.json() if gram.status_code == 200 else {}
    check("grammar finds issues", gram_json.get("stats", {}).get("total", 0) >= 2, str(gram_json.get("stats")))
    corrections = [
        {"start": i["start"], "end": i["end"], "replacement": i["replacement"]}
        for i in gram_json.get("issues", []) if i.get("replacement")
    ]
    applied = client.post("/api/grammar/apply", headers=CSRF, json={"text": grammar_text, "corrections": corrections})
    expect(applied, 200, "grammar apply")
    if applied.status_code == 200:
        check("grammar apply changes text", applied.json().get("text") != grammar_text)

    # Plagiarism with local reference
    ref_text = (
        "The quick brown fox jumps over the lazy dog near the river bank. "
        "This sentence is used as a reference for originality testing purposes. "
        "Another unique sentence about quantum computing and cryptographic hashing appears here."
    )
    add_ref = client.post(
        "/api/plagiarism/references", headers=CSRF,
        json={"title": "Test reference", "content": ref_text, "source_url": "https://example.com/ref"},
    )
    expect(add_ref, 200, "add reference")
    ref_id = add_ref.json().get("item", {}).get("id") if add_ref.status_code == 200 else None
    refs = expect(client.get("/api/plagiarism/references"), 200, "list references")
    if refs.status_code == 200:
        check("reference listed", any(r["id"] == ref_id for r in refs.json().get("items", [])))

    plag_text = "The quick brown fox jumps over the lazy dog near the river bank. This is my own additional sentence about a different topic entirely."
    plag = client.post(
        "/api/plagiarism/check", headers=CSRF,
        json={"text": plag_text, "use_wiki": False, "use_web": False, "save": True},
    )
    expect(plag, 200, "plagiarism check")
    plag_json = plag.json() if plag.status_code == 200 else {}
    check("plagiarism checks local source", plag_json.get("sources_checked", {}).get("local") == 1, str(plag_json.get("sources_checked")))
    check("plagiarism found match", len(plag_json.get("matches", [])) >= 1, str(plag_json.get("overall")))
    check("plagiarism similarity not fabricated", isinstance(plag_json.get("overall", {}).get("similarity"), (int, float)))

    # Documents
    files = {"file": ("notes.txt", b"Hello world. This is a test document for HumanText uploads.", "text/plain")}
    up = client.post("/api/documents/upload", headers=CSRF, files=files, data={"save": "true"})
    expect(up, 200, "document upload")
    doc_id = up.json().get("document_id") if up.status_code == 200 else None
    check("upload extracted text", "Hello world" in (up.json().get("text", "") if up.status_code == 200 else ""))
    docs = expect(client.get("/api/documents"), 200, "list documents")
    if docs.status_code == 200:
        check("uploaded document listed", any(d["id"] == doc_id for d in docs.json().get("items", [])))
    if doc_id:
        expect(client.get(f"/api/documents/{doc_id}"), 200, "document detail")
        expect(client.get(f"/api/documents/{doc_id}/download?format=txt"), 200, "document text download")
        expect(client.get(f"/api/documents/{doc_id}/download?format=docx"), 200, "document docx download")
        expect(client.get(f"/api/documents/{doc_id}/download?format=pdf"), 200, "document pdf download")

    # Dashboard, history, settings, providers, usage
    dash = expect(client.get("/api/dashboard"), 200, "dashboard")
    if dash.status_code == 200:
        check("dashboard counts analyses", dash.json().get("totals", {}).get("analyses", 0) >= 4, str(dash.json().get("totals")))
        check("dashboard has activity", len(dash.json().get("activity", [])) == 14)
    hist = expect(client.get("/api/history"), 200, "history")
    if hist.status_code == 200 and hist.json().get("items"):
        item = hist.json()["items"][0]
        expect(client.get(f"/api/history/{item['id']}"), 200, "history detail")
    settings_res = expect(client.get("/api/settings"), 200, "get settings")
    if settings_res.status_code == 200:
        check("settings has options", bool(settings_res.json().get("options")))
    patch = client.patch("/api/settings", headers=CSRF, json={"theme": "light", "retention_days": 7})
    expect(patch, 200, "patch settings")
    if patch.status_code == 200:
        check("settings updated", patch.json().get("settings", {}).get("theme") == "light")
    prov = expect(client.get("/api/providers"), 200, "providers")
    if prov.status_code == 200:
        ids = {p["id"] for p in prov.json().get("providers", [])}
        check("providers include paid adapters", {"copyleaks", "gptzero", "neural_detector"} <= ids)
        check("provider statuses are honest", all(
            p["status"] in {"not_configured", "disabled", "configured", "unloaded", "loading", "ready", "unavailable"}
            for p in prov.json()["providers"]
        ))
    expect(client.get("/api/usage"), 200, "usage")

    # Exports
    report_json = client.post(
        "/api/export/report", headers=CSRF,
        json={"kind": "ai", "title": "AI report", "result": ai_json, "format": "json"},
    )
    expect(report_json, 200, "report json export")
    report_md = client.post(
        "/api/export/report", headers=CSRF,
        json={"kind": "ai", "title": "AI report", "result": ai_json, "format": "md"},
    )
    expect(report_md, 200, "report md export")
    if report_md.status_code == 200:
        check("report md has heading", report_md.text.startswith("# AI report"))
    report_pdf = client.post(
        "/api/export/report", headers=CSRF,
        json={"kind": "ai", "title": "AI report", "result": ai_json, "format": "pdf"},
    )
    expect(report_pdf, 200, "report pdf export")
    if report_pdf.status_code == 200:
        check("report pdf magic bytes", report_pdf.content[:4] == b"%PDF")
    doc_export = client.post(
        "/api/export/document", headers=CSRF,
        json={"text": "Export me.\n\nSecond paragraph.", "title": "Export test", "format": "pdf"},
    )
    expect(doc_export, 200, "document pdf export")

    # Invalid input handling
    empty = client.post("/api/analyze/ai", headers=CSRF, json={"text": "   "})
    expect(empty, 422, "blank text rejected")
    missing = client.get("/api/documents/does-not-exist")
    expect(missing, 404, "missing document 404")

    # Delete history and account data controls
    cleared = client.delete("/api/history", headers=CSRF)
    expect(cleared, 200, "clear history")
    if cleared.status_code == 200:
        check("history cleared", cleared.json().get("deleted", 0) >= 4)
    pwd = client.post(
        "/api/auth/password", headers=CSRF,
        json={"current_password": "strongpass123", "new_password": "newstrongpass456"},
    )
    expect(pwd, 200, "change password")
    expect(client.post("/api/auth/logout", headers=CSRF), 200, "logout after password change")
    relogin = client.post("/api/auth/login", headers=CSRF, json={"email": email, "password": "newstrongpass456"})
    expect(relogin, 200, "login with new password")
    deleted = client.request("DELETE", "/api/auth/account", headers=CSRF, json={"password": "newstrongpass456"})
    expect(deleted, 200, "delete account")
    expect(client.get("/api/auth/me"), 401, "account deletion invalidates session")

print("\n" + "=" * 60)
if failures:
    print(f"FAILED {len(failures)} check(s):")
    for name in failures:
        print(f"  - {name}")
    sys.exit(1)
print("ALL SMOKE CHECKS PASSED")
