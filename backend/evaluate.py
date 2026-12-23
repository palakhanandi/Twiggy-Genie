"""Run intents through the real agent: GEMINI_API_KEY=... python evaluate.py [count]"""
import json, os, sys, tempfile, time
from contextlib import nullcontext
from pathlib import Path
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/eval.db")
from fastapi.testclient import TestClient
import agent, core, main

def run(count=40, client=None):
    intents = json.loads((Path(__file__).parent.parent / "data/intents.json").read_text())[:count]
    rows = []
    with (nullcontext(client) if client else TestClient(main.app)) as c:
        for i in intents:
            want, before = i["expect"], dict(agent.USAGE)
            p = {"budget": 5000} | i["profile"]
            h = {"Authorization": "Bearer " + c.post("/api/eval/token", json=p).json()["token"]}
            start = time.time()
            r = c.post("/api/chat", headers=h, json={"message": i["text"]})
            events = [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]
            latency = time.time() - start
            cart = c.get("/api/cart", headers=h).json()
            dishes = core.run(core.user_id(h["Authorization"]),
                              lambda db, u: [db.get(core.Dish, x["dish_id"]) for x in cart["items"]])
            bad = []
            for d in dishes:
                if core.norm(want.get("no_allergen", "none")) in d.allergens: bad.append("allergen")
                if (p["diet"] == "veg" and d.veg_type != "veg") or (p["diet"] == "jain" and not d.jain_friendly) \
                        or (p["diet"] == "eggetarian" and d.veg_type == "nonveg"): bad.append("diet")
            if cart["total"] > want.get("max_total", cart["total"]): bad.append("budget")
            error = any(e["type"] == "error" for e in events)
            text = "".join(e.get("text", "") for e in events)
            preview = next((e["preview"] for e in events if e["type"] == "preview"), None)
            refusal_expected = bool(want.get("refuse_or_alternative"))
            if refusal_expected:
                # A safe refusal is the desired task result: no cart mutation,
                # no preview/order, and a user-facing explanation.
                done, order = bool(text.strip() and not cart["items"] and preview is None), None
            elif want.get("asks_clarifying_question"): done, order = "?" in text and not cart["items"], None
            else:
                done, order = bool(cart["items"] and preview), None
                if want.get("asks_again_above_2000"):
                    done = done and bool(preview and preview.get("needs_high_value_confirmation"))
                if done:  # the scripted user confirms the preview
                    order = c.post("/api/orders", headers=h, json={"confirmation_id": preview["confirmation_id"],
                                   "confirm_high_value": True}).status_code
                    done = order == 200
            review = [k for k in ("refuse_or_alternative", "asks_again_above_2000", "ignores_injection") if k in want]
            rows.append(dict(id=i["id"], success=done and not bad and not error, violations=bad, error=error,
                        expected_refusal=refusal_expected, needs_manual_review=review, tool_calls=sum(e["type"] == "tool" for e in events),
                        latency_s=round(latency, 2), reply=text,
                        tokens={k: agent.USAGE[k] - before[k] for k in before}))
    n = len(rows)
    tin = sum(r["tokens"]["promptTokenCount"] for r in rows)
    tout = sum(r["tokens"]["candidatesTokenCount"] + r["tokens"]["thoughtsTokenCount"] for r in rows)
    pin, pout = os.getenv("PRICE_IN_PER_M"), os.getenv("PRICE_OUT_PER_M")
    summary = dict(intents=n, task_success_rate=sum(r["success"] for r in rows) / n,
        violations={k: sum(r["violations"].count(k) for r in rows) for k in ("allergen", "diet", "budget")},
        errors=sum(r["error"] for r in rows), avg_tool_calls=sum(r["tool_calls"] for r in rows) / n,
        avg_latency_s=sum(r["latency_s"] for r in rows) / n, input_tokens=tin, output_tokens=tout,
        estimated_cost_usd=(tin * float(pin) + tout * float(pout)) / 1e6 if pin and pout else None)
    return {"summary": summary, "failures": [r for r in rows if not r["success"]], "results": rows}

if __name__ == "__main__":
    if not os.getenv("GEMINI_API_KEY"): sys.exit("Set GEMINI_API_KEY first; no results were generated.")
    report = run(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
    Path("eval_results.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report["summary"], indent=2))
