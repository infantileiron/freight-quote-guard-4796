import re

from .engine import evaluate
from .finance import number, summarize


def register(payload, records, policy, context):
    key, query = payload.get("id"), payload.get("query")
    if not isinstance(key, str) or not re.fullmatch(r"FD-[0-9]{3,10}", key) or any(row["id"] == key for row in records):
        raise ValueError("unique disclosure ID required")
    if not isinstance(query, dict):
        raise ValueError("provide the exact quote search")
    view = evaluate(query, records, policy, context)
    item = next((row for row in view["items"] if row["id"] == payload.get("quote_id")), None)
    if not item or item["quote_revision"] != payload.get("quote_revision") or not view["experiment"]:
        raise ValueError("quote is unavailable for this disclosure experiment")
    # The accepting window is captured from this inquiry, not from whichever
    # schedule is on duty later when the voucher is claimed.
    exposure = {"id": key, "kind": "exposure", "quote_id": item["id"], "quote_revision": item["quote_revision"],
                "experiment_revision": view["experiment_revision"], "experiment": view["experiment"], "account": query["account"],
                "channel": query["channel"], "actor": context["actor"], "band": view["view"], "amount": item["amount"],
                "signable": item["signable"], "minute": query.get("minute", policy["minute"]), "state": "seen"}
    return {"changes": [exposure], "response": {"registered": key, "window": item["window"], "layout": view["view"],
                                                "signable": item["signable"], "amount": item["amount"]}}


def apply(command, payload, records, policy, context):
    if command == "register_disclosure":
        return register(payload, records, policy, context)
    if command != "confirm_charged_total" or context["role"] != "publisher":
        raise ValueError("confirmed payment requires finance publisher")
    event = next((row for row in records if row["id"] == payload.get("id") and row.get("kind") == "exposure"), None)
    if event is None or event["state"] != "seen" or any(payload.get(name) != event[name] for name in ("account", "channel", "quote_revision")):
        raise ValueError("confirmation is not bound to this open exposure")
    minute = number(payload.get("minute"), "confirmation minute", event["minute"], event["minute"] + policy["confirm_age"])
    amount = number(payload.get("amount"), "confirmed freight amount")
    mismatch = abs(amount - event["amount"]) > policy["tolerance"]
    row = {**event, "state": "confirmed", "confirmed_minute": minute, "amount_seen": amount, "mismatch": mismatch,
           "confirmation_generation": context["generation"] + 1}
    changes = [row]
    experiment = next((prior for prior in records if prior["id"] == event["experiment"]), None)
    gate = False
    if experiment and experiment["state"] == "open" and experiment["revision"] == event["experiment_revision"] and event["band"] == "itemized":
        samples, failures = summarize([prior for prior in records if prior["id"] != row["id"]] + [row], experiment, "itemized")
        gate = samples >= policy["min_confirmations"] and failures * 10000 > samples * policy["failure_limit_bp"]
        if gate:
            changes.append({**experiment, "state": "stopped", "stopped_generation": context["generation"] + 1,
                            "guardrail": {"accounts": samples, "mismatches": failures}})
    return {"changes": changes, "response": {"id": row["id"], "window": row["experiment"], "delta": amount - event["amount"],
                                             "guardrail": gate}}
