from hashlib import blake2s
import re


ACCOUNT = re.compile(r"[a-z][a-z0-9-]{2,40}")


def number(raw, label, minimum=0, maximum=9_999_999):
    if type(raw) is not int or not minimum <= raw <= maximum:
        raise ValueError(f"invalid {label}")
    return raw


def account(raw):
    if not isinstance(raw, str) or not ACCOUNT.fullmatch(raw):
        raise ValueError("unknown quote account format")
    return raw


def subtotal(row):
    return sum(number(row.get(name), f"quote {name}") for name in ("base", "service", "insurance"))


def bucket(experiment, member, channel):
    value = blake2s(f"{experiment}\0{member}\0{channel}".encode(), digest_size=8).digest()
    return int.from_bytes(value, "big") % 10_000


def choose_experiment(rows, channel, cohort, minute):
    active = [row for row in rows if row.get("kind") == "experiment" and row.get("channel") == channel
              and row.get("cohort") == cohort and number(row.get("from"), "experiment start") <= minute
              < number(row.get("until"), "experiment end")]
    if len(active) > 1:
        return None, "overlapping_policies"
    if not active:
        return None, "outside_experiment"
    if active[0].get("state") != "open":
        return active[0], "amount_guardrail"
    return active[0], None


def summarize(rows, experiment, band):
    trusted = [row for row in rows if row.get("kind") == "exposure" and row.get("state") == "confirmed"
               and row.get("experiment") == experiment["id"] and row.get("experiment_revision") == experiment["revision"]
               and row.get("channel") == experiment["channel"] and row.get("band") == band]
    latest = {}
    for row in trusted:
        key = account(row.get("account"))
        ordering = (number(row.get("confirmed_minute"), "confirmation minute"), row["id"])
        if key not in latest or ordering > latest[key][0]:
            latest[key] = (ordering, row)
    return len(latest), sum(row.get("mismatch") is True for _, row in latest.values())
