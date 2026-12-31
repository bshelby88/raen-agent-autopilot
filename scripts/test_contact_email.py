#!/usr/bin/env python3
"""Unit tests for the autopilot contact-email filter (no network)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from autopilot import is_valid_contact_email  # noqa: E402


class TestContactEmail(unittest.TestCase):
    def test_accepts_real_owner_addresses(self):
        self.assertTrue(is_valid_contact_email("hello@aipaygen.com", "https://aipaygen.com"))
        self.assertTrue(is_valid_contact_email("thezonemedia@gmail.com", "https://api.knowapi.dev"))
        self.assertTrue(is_valid_contact_email("info@chiemgaufilms.de", "https://agent.chiemgaufilms.com"))
        self.assertTrue(is_valid_contact_email("kadyrbekovhamit@gmail.com", "https://www.gero.uz"))
        self.assertTrue(is_valid_contact_email("patrol@verdictrow.com", "https://list-smith-production.up.railway.app"))

    def test_rejects_placeholder_and_impersonation_addresses(self):
        self.assertFalse(is_valid_contact_email("a@x.com", "https://api.vextorium.com"))
        self.assertFalse(is_valid_contact_email("ceo@apple.com", "https://agensi.opendata.best"))
        self.assertFalse(is_valid_contact_email("support@github.com", "https://some-x402-service.dev"))

    def test_rejects_reserved_and_example_placeholder_domains(self):
        self.assertFalse(is_valid_contact_email("alan@example.org", "https://www.gethandora.com"))
        self.assertFalse(is_valid_contact_email("buyer1@example.fr", "https://radarbg.com"))
        self.assertFalse(is_valid_contact_email("hi@sub.example.net", "https://sub.example.net"))
        self.assertFalse(is_valid_contact_email("hi@service.example", "https://service.example"))
        self.assertFalse(is_valid_contact_email("hi@foo.test", "https://foo.test"))
        self.assertFalse(is_valid_contact_email("hi@foo.invalid", "https://foo.invalid"))
        self.assertFalse(is_valid_contact_email("hi@example.co.uk", "https://example.co.uk"))
        self.assertTrue(is_valid_contact_email("hi@myexample.com", "https://myexample.com"))
        self.assertTrue(is_valid_contact_email("hi@examplelabs.io", "https://examplelabs.io"))

    def test_rejects_typo_domains_and_placeholder_locals(self):
        self.assertFalse(is_valid_contact_email("founder@gmial.com", "https://iceagegamer.com"))
        self.assertFalse(is_valid_contact_email("jane.doe@gmail.com", "https://x402.ochinimus.app"))
        self.assertFalse(is_valid_contact_email("abc@x402.bankr.bot", "https://x402.agentutility.ai"))
        self.assertFalse(is_valid_contact_email("test@gmail.com", "https://some-x402.dev"))
        self.assertTrue(is_valid_contact_email("support@amnt.io", "https://amnt.io"))
        self.assertTrue(is_valid_contact_email("dshah@hubspot.com", "https://api.getanyapi.com"))

    def test_vendor_domain_allowed_for_its_own_origin(self):
        self.assertTrue(is_valid_contact_email("secevent@apple.com", "https://www.apple.com"))

    def test_rejects_noise_and_malformed(self):
        self.assertFalse(is_valid_contact_email("noreply@sentry.io", "https://sentry.io"))
        self.assertFalse(is_valid_contact_email("john.doe@example.com", "https://example.com"))
        self.assertFalse(is_valid_contact_email("not-an-email", "https://a.com"))
        self.assertFalse(is_valid_contact_email("a@aipaygen.com", "https://aipaygen.com"))
        self.assertFalse(is_valid_contact_email("7@netlobo.com", "https://shop.obols.net"))
        self.assertTrue(is_valid_contact_email("hi@relaystation.ai", "https://api.relaystation.ai"))
        self.assertFalse(is_valid_contact_email("owner@localhost", "http://localhost:3000"))
        self.assertFalse(is_valid_contact_email("x@a.b", "https://a.b"))
        self.assertFalse(is_valid_contact_email("", "https://a.com"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
