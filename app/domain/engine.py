from .finance import account, bucket, choose_experiment, number, subtotal


def evaluate(query, records, policy, context):
    if not {"account", "cohort", "channel"} <= query.keys():
        return {"items": [], "status": "need_account_channel"}
    member = account(query["account"])
    channel, cohort = query["channel"], query["cohort"]
    if channel not in policy["channels"] or cohort not in policy["cohorts"]:
        raise ValueError("invalid checkout channel or cohort")
    now = number(query.get("minute", policy["minute"]), "checkout minute")
    text = query.get("text", "")
    if not isinstance(text, str) or len(text) > 160:
        raise ValueError("short freight lane description required")
    experiment, cause = choose_experiment(records, channel, cohort, now)
    if experiment and cause is None:
        assigned = bucket(experiment["id"], member, channel) < number(experiment.get("rollout"), "rollout", maximum=10000)
        cause = None if assigned else "control_bucket"
    view = "itemized" if cause is None else "summary"
    breakdown = query.get("require_breakdown", False)
    if type(breakdown) is not bool:
        raise ValueError("require_breakdown must be boolean")
    if breakdown and view != "itemized":
        return {"items": [], "view": view, "reason": cause, "status": "breakdown_unavailable"}
    items, corrupt = [], 0
    for row in records:
        if row.get("kind") != "quote" or row.get("state") != "available" or row.get("channel") != channel:
            continue
        try:
            if now >= number(row.get("expires"), "quote expiry") or not set(text.casefold().split()) <= set(row["title"].casefold().split()):
                continue
            amount = subtotal(row)
            terms = {key: row[key] for key in ("base", "service", "insurance")} if view == "itemized" else None
            items.append({"id": row["id"], "quote_revision": row["revision"], "amount": amount,
                          "currency": policy["currency"], "expires": row["expires"], "layout": view, "components": terms})
        except (ValueError, KeyError, AttributeError):
            corrupt += 1
    items.sort(key=lambda item: (item["amount"], -item["expires"], item["id"]))
    return {"items": items, "view": view, "reason": cause, "experiment": experiment["id"] if experiment else None,
            "experiment_revision": experiment["revision"] if experiment else None, "quarantined": corrupt}
