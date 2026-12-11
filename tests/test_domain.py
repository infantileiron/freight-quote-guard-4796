from unittest import TestCase

from app.domain.contracts import DEMOS, EXPERIMENT, MAIN, POLICY, RECORDS, SEED
from app.domain.engine import evaluate
from app.domain.finance import bucket, summarize
from app.domain.workflow import apply


ACTOR = {"actor": "finance-lead", "role": "publisher", "generation": 1}
CONFIRM = {"id": "FD-630", "account": "west-mill", "channel": "account-web", "quote_revision": 1, "amount": 5400, "minute": 39}


def merge(changes):
    rows = {row["id"]: row for row in RECORDS}
    rows.update({row["id"]: row for row in changes})
    return list(rows.values())


class FreightGuardTests(TestCase):
    def test_seed(self):
        for query, expected in DEMOS:
            self.assertEqual(next((row["id"] for row in evaluate(query, RECORDS, POLICY, ACTOR)["items"]), None), expected)

    def test_quote_disclosure_differences_preserve_subtotal(self):
        itemized = evaluate(MAIN, RECORDS, POLICY, ACTOR)["items"][0]
        simple = evaluate({**MAIN, "cohort": "one-off"}, RECORDS, POLICY, ACTOR)["items"][0]
        self.assertEqual(itemized["amount"], simple["amount"])
        self.assertIsNone(simple["components"])
        self.assertEqual(sum(itemized["components"].values()), 5000)

    def test_overlap_fails_to_summary(self):
        duplicate = {**EXPERIMENT, "id": "EXP-56"}
        self.assertEqual(evaluate(MAIN, merge([duplicate]), POLICY, ACTOR)["reason"], "overlapping_policies")

    def test_account_assignment_stable_but_distinct_by_channel(self):
        for i in range(24):
            member = f"west-mill-{i}"
            self.assertEqual(bucket("EXP-55", member, "account-web"), bucket("EXP-55", member, "account-web"))
        self.assertNotEqual(bucket("EXP-55", "west-mill", "account-web"), bucket("EXP-55", "west-mill", "desk"))

    def test_confirm_trips_guardrail_and_delivers_summary(self):
        result = apply("confirm_charged_total", CONFIRM, RECORDS, POLICY, ACTOR)
        self.assertTrue(result["response"]["guardrail"])
        outcome = evaluate(MAIN, merge(result["changes"]), POLICY, ACTOR)
        self.assertEqual(outcome["view"], "summary")
        self.assertEqual(outcome["reason"], "amount_guardrail")

    def test_duplicate_channel_cannot_submit_confirmation(self):
        with self.assertRaisesRegex(ValueError, "open exposure"):
            apply("confirm_charged_total", {**CONFIRM, "channel": "desk"}, RECORDS, POLICY, ACTOR)

    def test_stale_experiment_receipt_does_not_trip_new_revision(self):
        result = apply("confirm_charged_total", CONFIRM, merge([{**EXPERIMENT, "revision": 2}]), POLICY, ACTOR)
        self.assertFalse(result["response"]["guardrail"])

    def test_repeated_receipts_account_only_once(self):
        rows = [dict(SEED, id=f"FD-63{i}", state="confirmed", confirmed_minute=36+i, mismatch=i == 4) for i in range(1, 5)]
        self.assertEqual(summarize(rows, EXPERIMENT, "itemized"), (1, 1))

    def test_late_confirmation_has_no_guardrail_weight(self):
        with self.assertRaisesRegex(ValueError, "confirmation minute"):
            apply("confirm_charged_total", {**CONFIRM, "minute": 40}, RECORDS, POLICY, ACTOR)
