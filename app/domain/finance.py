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


def assigned(experiment, member, channel):
    return bucket(experiment["id"], member, channel) < number(experiment.get("rollout"), "rollout", maximum=10000)


def choose_experiment(rows, channel, cohort, minute, member=None):
    """Pick the single on-duty window for this lane.

    A closed (stopped) schedule is not on duty: it never shadows an open window,
    and only decides the fallback when nothing else covers the minute. A minute
    covered by two open schedules is only a data conflict when both make the same
    offer; windows that disagree about itemized signing are two valid windows.
    """
    active = [row for row in rows if row.get("kind") == "experiment" and row.get("channel") == channel
              and row.get("cohort") == cohort and number(row.get("from"), "experiment start") <= minute
              < number(row.get("until"), "experiment end")]
    if not active:
        return None, "outside_experiment"
    open_rows = sorted((row for row in active if row.get("state") == "open"), key=lambda row: row["id"])
    if not open_rows:
        return sorted(active, key=lambda row: row["id"])[0], "amount_guardrail"
    if len(open_rows) == 1:
        return open_rows[0], None
    if member is not None:
        offered = [row for row in open_rows if assigned(row, member, channel)]
        refused = [row for row in open_rows if not assigned(row, member, channel)]
        if offered and refused:
            # Two windows may each accept this ticket at the same price. The
            # shipper can only return one voucher for reimbursement, and a
            # total-only voucher cannot carry the three signed fees. Choose the
            # window that can sign them and name it on the voucher so the
            # shipper sees what this voucher can sign before claiming.
            return offered[0], None
        if not offered:
            # Nobody signs itemized; name one accepting window (total only).
            return open_rows[0], "control_bucket"
    return None, "overlapping_policies"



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
