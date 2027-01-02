#!/usr/bin/env python3
"""Unit tests for the outreach follow-up sequence (no network)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from autopilot import followup_plan, followup_body, parse_iso  # noqa: E402


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


SENT = {
    "old.example-owner.com": {"url": "https://old.example-owner.com/api/x", "email": "alice@old.example-owner.com",
                                "at": "2026-12-01T00:00:00Z", "grade": "C",
                                "subject": "Your x402 endpoint old.example-owner.com graded C (PRICE_DRIFT)"},
    "fresh.example-owner.com": {"url": "https://fresh.example-owner.com/api/x", "email": "bob@fresh.example-owner.com",
                                  "at": "2026-12-29T00:00:00Z", "grade": "F",
                                  "subject": "Your x402 endpoint fresh.example-owner.com graded F (DEAD)"},
    "replied.example-owner.com": {"url": "https://replied.example-owner.com/api/x", "email": "carol@replied.example-owner.com",
                                     "at": "2026-11-01T00:00:00Z", "grade": "C",
                                     "subject": "Your x402 endpoint replied.example-owner.com graded C",
                                     "replied_at": "2026-11-02T00:00:00Z"},
    "optout.example-owner.com": {"url": "https://optout.example-owner.com/api/x", "email": "dave@optout.example-owner.com",
                                   "at": "2026-11-01T00:00:00Z", "grade": "C",
                                   "subject": "Your x402 endpoint optout.example-owner.com graded C"},
}


class TestFollowupPlan(unittest.TestCase):
    def test_no_followup_before_day_3(self):
        due = followup_plan(SENT, {}, ["optout.example-owner.com"], dt("2026-12-02T00:00:00Z"))
        self.assertEqual(due, [])

    def test_stage1_due_after_3_days_and_skips_replied_optout_fresh(self):
        due = followup_plan(SENT, {}, ["optout.example-owner.com"], dt("2026-12-05T00:00:00Z"))
        self.assertEqual([d["dom"] for d in due], ["old.example-owner.com"])
        self.assertEqual(due[0]["stage"], 1)
        self.assertEqual(due[0]["email"], "alice@old.example-owner.com")

    def test_replied_flag_in_sent_record_also_skips(self):
        sent = {"x.example-owner.com": dict(SENT["old.example-owner.com"], replied_at="2026-12-02T00:00:00Z")}
        self.assertEqual(followup_plan(sent, {}, [], dt("2026-12-10T00:00:00Z")), [])

    def test_stage2_only_after_day_10_and_then_stop(self):
        fups = {"old.example-owner.com": {"stage": 1, "last_at": "2026-12-05T00:00:00Z"}}
        # 6 days after stage 1 = day 9 after first send -> not yet
        self.assertEqual(followup_plan(SENT, fups, ["optout.example-owner.com"], dt("2026-12-11T00:00:00Z")), [])
        # day 10 -> stage 2
        due = followup_plan(SENT, fups, ["optout.example-owner.com"], dt("2026-12-12T00:00:00Z"))
        self.assertEqual([(d["dom"], d["stage"]) for d in due], [("old.example-owner.com", 2)])
        # after stage 2 -> sequence complete for old (fresh is unrelated and still stage 1 by then)
        fups2 = {"old.example-owner.com": {"stage": 2, "last_at": "2026-12-12T00:00:00Z"}}
        self.assertEqual(followup_plan(SENT, fups2, ["optout.example-owner.com"], dt("2027-01-30T00:00:00Z")),
                         [{"dom": "fresh.example-owner.com", "email": "bob@fresh.example-owner.com",
                           "url": "https://fresh.example-owner.com/api/x", "grade": "F",
                           "subject": "Your x402 endpoint fresh.example-owner.com graded F (DEAD)",
                           "first_at": "2026-12-29T00:00:00Z", "stage": 1}])
        sent_old_only = {"old.example-owner.com": SENT["old.example-owner.com"]}
        self.assertEqual(followup_plan(sent_old_only, fups2, [], dt("2027-01-30T00:00:00Z")), [])

    def test_placeholder_and_impersonation_emails_never_get_followups(self):
        sent = {
            "agensi.opendata.best": {"url": "https://agensi.opendata.best/api/x", "email": "ceo@apple.com",
                                        "at": "2026-12-29T04:51:09Z", "grade": "C",
                                        "subject": "Your x402 endpoint agensi.opendata.best graded C"},
            "api.vextorium.com": {"url": "https://api.vextorium.com/x", "email": "a@x.com",
                                     "at": "2026-12-29T04:51:25Z", "grade": "C",
                                     "subject": "Your x402 endpoint api.vextorium.com graded C"},
            "gethandora.com": {"url": "https://www.gethandora.com/api", "email": "alan@example.org",
                                 "at": "2026-12-30T05:49:55Z", "grade": "F",
                                 "subject": "Your x402 endpoint gethandora.com graded F"},
            "radarbg.com": {"url": "https://radarbg.com/x", "email": "buyer1@example.fr",
                             "at": "2026-12-30T05:50:11Z", "grade": "C",
                             "subject": "Your x402 endpoint radarbg.com graded C"},
        }
        self.assertEqual(followup_plan(sent, {}, [], dt("2027-01-01T05:49:00Z")), [])
        # A real owner address for a vendor domain still gets its follow-up.
        sent_ok = {"shop.example-owner.com": {"url": "https://www.apple.com/x", "email": "secevent@apple.com",
                                                 "at": "2026-12-29T00:00:00Z", "grade": "C",
                                                 "subject": "s"}}
        due = followup_plan(sent_ok, {}, [], dt("2027-01-02T00:00:00Z"))
        self.assertEqual([d["dom"] for d in due], ["shop.example-owner.com"])

    def test_custom_delays(self):
        due = followup_plan(SENT, {}, ["optout.example-owner.com"], dt("2026-12-06T00:00:00Z"), after_days=[5])
        self.assertEqual([(d["dom"], d["stage"]) for d in due], [("old.example-owner.com", 1)])
        # one threshold = one follow-up only
        fups1 = {"old.example-owner.com": {"stage": 1, "last_at": "2026-12-06T00:00:00Z"}}
        sent_old = {"old.example-owner.com": SENT["old.example-owner.com"]}
        self.assertEqual(followup_plan(sent_old, fups1, ["optout.example-owner.com"], dt("2027-01-30T00:00:00Z"),
                                       after_days=[5]), [])
        # two thresholds: stage 2 at day 10
        self.assertEqual([(d["dom"], d["stage"]) for d in
                           followup_plan(SENT, fups1, ["optout.example-owner.com"], dt("2026-12-16T00:00:00Z"),
                                         after_days=[5, 10])],
                         [("old.example-owner.com", 2)])


class TestFollowupBody(unittest.TestCase):
    def test_stage1_body_has_order_path_stop_and_threads_subject(self):
        rec = SENT["old.example-owner.com"]
        subj, body = followup_body(rec, 1, "https://shipgate402.fly.dev")
        self.assertEqual(subj, "Re: Your x402 endpoint old.example-owner.com graded C (PRICE_DRIFT)")
        self.assertIn("https://shipgate402.fly.dev/order.html", body)
        self.assertIn("https://shipgate402.fly.dev/correctness-index.md", body)
        self.assertIn("149 USDC", body)
        self.assertIn("STOP", body)
        self.assertIn("old.example-owner.com", body)

    def test_stage2_is_final_and_differs(self):
        rec = SENT["old.example-owner.com"]
        s1, b1 = followup_body(rec, 1, "https://shipgate402.fly.dev")
        s2, b2 = followup_body(rec, 2, "https://shipgate402.fly.dev")
        self.assertEqual(s1, s2)
        self.assertNotEqual(b1, b2)
        self.assertIn("Last note", b2)
        self.assertIn("STOP", b2)

    def test_body_falls_back_when_url_missing(self):
        subj, body = followup_body({"email": "x@y.z", "subject": "S", "grade": "F"}, 1, "https://shipgate402.fly.dev")
        self.assertEqual(subj, "Re: S")
        self.assertIn("x402 Correctness Index grade F", body)


class TestParseIso(unittest.TestCase):
    def test_parses_z_and_offset_and_rejects_garbage(self):
        self.assertEqual(parse_iso("2026-12-01T00:00:00Z"), datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual(parse_iso("2026-12-01T00:00:00+00:00"), datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertIsNone(parse_iso(""))
        self.assertIsNone(parse_iso(None))
        self.assertIsNone(parse_iso("not-a-date"))


if __name__ == "__main__":
    unittest.main()
