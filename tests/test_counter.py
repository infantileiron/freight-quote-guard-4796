from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time

from app.access import Actor
from app.domain.contracts import EXPERIMENT, MAIN
from app.errors import BusinessError
from tests.support import CatalogCase, VIEWER


def window(key, start, state="open", **extra):
    return {**EXPERIMENT, "id": key, "from": start, "until": start + 1, "state": state, "revision": 1, **extra}


class CounterTests(CatalogCase):
    def publish_schedule(self, rows):
        """Replace the seed schedule (an open window over minutes 20–80)."""
        self.seed()
        events = [{"id": "EXP-55", "sequence": 2, "withdrawn": True}]
        events += [{"id": row["id"], "sequence": 1, "record": row} for row in rows]
        self.edit("ingest", {"events": events}, "schedule")
        state = self.catalog.status()
        self.edit("publish", {"expected_generation": state["generation"], "revision": 1}, "release")

    def query(self, minute, account="west-mill"):
        return self.catalog.search(VIEWER, {**MAIN, "minute": minute, "account": account})

    def test_closed_twin_schedule_does_not_disable_itemized_fees(self):
        schedule = [window(f"EXP-{20 + i}-on", 20 + i) for i in range(8)]
        schedule += [window(f"EXP-{20 + i}-closed", 20 + i, state="stopped") for i in range(8)]
        self.publish_schedule(schedule)
        for minute in range(20, 28):
            with self.subTest(minute=minute):
                result = self.query(minute)
                self.assertEqual(result["view"], "itemized")
                self.assertIsNone(result["reason"])
                self.assertEqual(sorted(result["items"][0]["components"]), ["base", "insurance", "service"])

    def test_closed_window_on_duty_still_reports_total_only(self):
        self.publish_schedule([window("EXP-closed", 20, state="stopped")])
        result = self.query(20)
        self.assertEqual(result["view"], "summary")
        self.assertEqual(result["reason"], "amount_guardrail")
        self.assertIsNone(result["items"][0]["components"])
        self.assertEqual(result["items"][0]["window"], "EXP-closed")

    def test_two_live_windows_pick_the_signable_one_and_show_it(self):
        # west-mill-3 is itemized under EXP-1 and control under EXP-2 at rollout 5000.
        self.publish_schedule([window("EXP-1", 20, rollout=5000), window("EXP-2", 20, rollout=5000)])
        first = self.query(20, account="west-mill-3")
        self.assertEqual(first["view"], "itemized")
        self.assertEqual(first["items"][0]["window"], "EXP-1")
        self.assertEqual(first["items"][0]["signable"], ["base", "service", "insurance"])
        # An account both windows refuse still gets exactly one summary window.
        other = self.query(20, account="west-mill-6")
        self.assertEqual(other["view"], "summary")
        self.assertIsNotNone(other["items"][0]["window"])


class VoucherTests(CatalogCase):
    def inquiry(self, minute=40):
        self.seed()
        result = self.catalog.search(VIEWER, {**MAIN, "minute": minute}, observe=True)
        return result["impression_id"], result

    def test_reference_yields_one_voucher_bound_to_accepting_window(self):
        reference, result = self.inquiry(35)
        first = self.catalog.claim(VIEWER, reference, "ACC-1")
        self.assertEqual(first["window"], result["items"][0]["window"])
        self.assertEqual(first["signable"], ["base", "service", "insurance"])
        self.assertEqual(self.catalog.voucher(VIEWER, reference), first)
        # A successor revision over the same window does not move the voucher.
        self.edit("ingest", {"events": [{"id": "EXP-55", "sequence": 2,
                  "record": {**EXPERIMENT, "revision": 2}}]}, "successor")
        state = self.catalog.status()
        self.edit("publish", {"expected_generation": state["generation"], "revision": 1}, "release")
        self.assertEqual(self.catalog.claim(VIEWER, reference, "ACC-2")["window"], first["window"])

    def test_retry_with_new_acceptance_number_does_not_issue_second_voucher(self):
        reference, _ = self.inquiry()
        first = self.catalog.claim(VIEWER, reference, "ACC-1")
        retry = self.catalog.claim(VIEWER, reference, "ACC-2")
        self.assertEqual(first, retry)
        self.assertEqual(first["reference"], reference)

    def test_summary_inquiry_has_no_signable_voucher(self):
        self.seed()
        reference = self.catalog.search(VIEWER, {**MAIN, "minute": 90}, observe=True)["impression_id"]
        with self.assertRaisesRegex(BusinessError, "signable"):
            self.catalog.claim(VIEWER, reference, "ACC-1")

    def test_concurrent_float_stays_under_latency_budget(self):
        self.seed()
        clerks = [Actor(f"clerk-{i}", "viewer") for i in range(4)]
        # Warm the file, WAL and page cache before timing the measured round.
        for index in range(4):
            self.catalog.search(clerks[index], {**MAIN, "minute": 20 + index}, observe=True)
        gate = Barrier(4)
        elapsed = []

        def handle(index):
            gate.wait(timeout=5)
            started = time.perf_counter()
            result = self.catalog.search(clerks[index % 4], {**MAIN, "minute": 20 + index % 8}, observe=True)
            self.catalog.claim(clerks[index % 4], result["impression_id"], f"ACC-{index}")
            elapsed.append((time.perf_counter() - started) * 1000)

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(handle, range(8)))
        elapsed.sort()
        p95 = elapsed[int(0.95 * len(elapsed)) - 1]
        self.assertLess(p95, 40, elapsed)
