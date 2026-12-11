"""Inquiry references and the one voucher each ticket may claim.

The accepting window is fixed when the inquiry is made. Claiming reads that
record, so a later schedule change cannot move the voucher to another window.
A reference yields at most one voucher; a retry with a fresh acceptance number
returns the same voucher instead of issuing another one.
"""
from app.errors import BusinessError, Forbidden, Missing
from app.jsoncodec import dump, load, text


def encode(reference, result):
    items = result.get("items") or []
    top = items[0] if items else None
    return {"reference": reference,
            "window": top.get("window") if top else None,
            "window_revision": top.get("window_revision") if top else None,
            "layout": result.get("view"), "reason": result.get("reason"),
            "signable": list(top.get("signable") or []) if top else [],
            "quote_id": top.get("id") if top else None,
            "quote_revision": top.get("quote_revision") if top else None,
            "amount": top.get("amount") if top else None,
            "currency": top.get("currency") if top else None,
            "expires": top.get("expires") if top else None,
            "components": dict(top.get("components")) if top and top.get("components") else None}


def record(db, actor, generation, reference, result):
    payload = encode(reference, result)
    db.execute("INSERT INTO inquiries(id,actor,generation,payload) VALUES (?,?,?,?)",
               (reference, actor, generation, dump(payload)))
    return payload


def inquiry(db, actor, reference):
    reference = text(reference, "reference", 64)
    row = db.execute("SELECT * FROM inquiries WHERE id=?", (reference,)).fetchone()
    if row is None:
        raise Missing("Inquiry reference does not exist")
    if row["actor"] != actor:
        raise Forbidden("Inquiry belongs to a different actor")
    return load(row["payload"])


def issue(db, actor, reference, request):
    """Redeem one inquiry reference into the single voucher it owns."""
    source = inquiry(db, actor, reference)
    request = text(request, "acceptance number", 96)
    saved = db.execute("SELECT * FROM vouchers WHERE actor=? AND request=?", (actor, request)).fetchone()
    if saved is not None:
        if saved["reference"] != source["reference"]:
            raise BusinessError("Acceptance number belongs to a different ticket")
        return load(saved["payload"])
    saved = db.execute("SELECT * FROM vouchers WHERE reference=?", (source["reference"],)).fetchone()
    if saved is not None:
        # This ticket already has its voucher; return it instead of issuing a second.
        return load(saved["payload"])

    saved = db.execute("SELECT * FROM vouchers WHERE reference=?", (source["reference"],)).fetchone()
    if saved is not None:
        # The ticket already has its voucher; never issue a second one.
        return load(saved["payload"])
    if not source["window"] or source["layout"] != "itemized" or not source["signable"]:
        raise BusinessError("This inquiry has no signable itemized quote")
    voucher = {"reference": source["reference"], "window": source["window"],
               "window_revision": source["window_revision"], "layout": source["layout"],
               "signable": source["signable"], "quote_id": source["quote_id"],
               "quote_revision": source["quote_revision"], "amount": source["amount"],
               "currency": source["currency"], "expires": source["expires"],
               "components": source["components"], "acceptance": request}
    db.execute("INSERT INTO vouchers(reference,actor,request,window,layout,payload) VALUES (?,?,?,?,?,?)",
               (source["reference"], actor, request, source["window"], source["layout"], dump(voucher)))
    return voucher


def read(db, actor, reference):
    reference = text(reference, "reference", 64)
    row = db.execute("SELECT * FROM vouchers WHERE reference=?", (reference,)).fetchone()
    if row is None:
        raise Missing("Voucher does not exist")
    if row["actor"] != actor:
        raise Forbidden("Voucher belongs to a different actor")
    return load(row["payload"])
