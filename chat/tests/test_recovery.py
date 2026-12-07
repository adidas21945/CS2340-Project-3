from django.test import TestCase
from django.urls import reverse

class RecoveryTests(TestCase):
    def setUp(self):
        self.url = reverse("chat:recovery")
        self.incident = {"affected": "parent", "shared": ["identity", "password"]}

    def test_two_screens_and_plan(self):
        self.assertContains(self.client.get(self.url), "Step 1 of 2")
        response = self.client.post(self.url, {**self.incident, "stage": "payment"})
        self.assertContains(response, "Step 2 of 2")
        response = self.client.post(self.url, {**self.incident, "stage": "plan", "payment": "gift", "when": "week"})
        self.assertContains(response, "gift card issuer")
        self.assertContains(response, "IdentityTheft.gov")
        self.assertContains(response, "Change the exposed password")
        self.assertContains(response, "Within the past week")
        self.assertContains(response, "Print or save as PDF")
        self.assertContains(response, "Share plan")
        self.assertLess(response.content.index(b"Do now"), response.content.index(b"Today</h2>"))
        self.assertLess(response.content.index(b"Today</h2>"), response.content.index(b"This week"))
        for _, steps in response.context["plan"]:
            self.assertTrue(all(step["url"].startswith("https://") for step in steps))

    def test_payment_methods_and_no_payment(self):
        for method, phrase in [("card", "card issuer"), ("bank", "wire transfer"), ("app", "payment app"), ("gift", "gift card issuer"), ("crypto", "cryptocurrency exchange"), ("cash", "Postal Inspection"), ("other", "financial institution")]:
            with self.subTest(method=method):
                response = self.client.post(self.url, {"stage": "plan", "affected": "me", "shared": "none", "payment": method, "when": "today"})
                self.assertContains(response, phrase)
        response = self.client.post(self.url, {"stage": "plan", "affected": "me", "shared": "none", "payment": "none", "when": "unknown"})
        self.assertNotContains(response, "gift card issuer")

    def test_invalid_input_cannot_create_plan(self):
        response = self.client.post(self.url, {"stage": "payment", "affected": "parent"})
        self.assertContains(response, "Step 1 of 2")
        response = self.client.post(self.url, {**self.incident, "stage": "plan", "payment": "bogus", "when": "today"})
        self.assertContains(response, "Step 2 of 2")
        self.assertContains(response, "Select a valid choice")
