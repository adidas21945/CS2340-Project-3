from django.test import TestCase
from django.urls import reverse

from chat.scamcheck import check_message


class ScamCheckTests(TestCase):
    def setUp(self):
        self.url = reverse("chat:scam_check")

    def test_page_loads_with_channel_choices(self):
        response = self.client.get(self.url)
        for label in ["Text message", "Email", "Phone call", "Social media"]:
            self.assertContains(response, label)
        self.assertIsNone(response.context["result"])

    def test_high_risk_names_type_signs_steps_and_links_to_recovery(self):
        message = "This is the IRS. You owe back taxes and a warrant is out for your arrest. Pay immediately with gift cards. Don't tell anyone."
        response = self.client.post(self.url, {"channel": "phone", "message": message})
        result = response.context["result"]
        self.assertEqual(result["risk"], "high")
        self.assertEqual(result["scam_type"]["name"], "Government impersonator scam")
        names = [s["name"] for s in result["signs"]]
        self.assertIn("Asks you to pay in an unusual way", names)
        self.assertIn("Threatens you", names)
        self.assertIn("Pressures you to act right away", names)
        self.assertContains(response, "Risk: High")
        self.assertContains(response, "Hang up")
        self.assertContains(response, "I already replied or paid")
        self.assertContains(response, f'action="{reverse("chat:recovery")}"')

    def test_every_reason_cites_a_source(self):
        result = check_message("text", "USPS: your package is on hold. Click https://usps-redeliver.xyz to verify your account within 24 hours.")
        cited = [result["scam_type"], *result["signs"], *result["steps"]]
        self.assertTrue(all(item["url"].startswith("https://") and item["source"] for item in cited))
        self.assertIn("7726", result["steps"][0]["text"])

    def test_family_emergency_suggests_calling_family(self):
        result = check_message("phone", "Grandma it's me, I was in an accident and I'm in jail. I need bail money. Please don't tell mom.")
        self.assertEqual(result["scam_type"]["name"], "Grandkid or family emergency scam")
        self.assertTrue(any("call your family member directly" in s["text"] for s in result["steps"]))

    def test_medium_and_low_risk(self):
        self.assertEqual(check_message("email", "Congratulations, you are a winner!")["risk"], "medium")
        low = check_message("social", "Hi, are we still meeting for lunch on Tuesday?")
        self.assertEqual(low["risk"], "low")
        self.assertIsNone(low["scam_type"])
        self.assertEqual(low["signs"], [])

    def test_low_risk_never_says_safe(self):
        response = self.client.post(self.url, {"channel": "text", "message": "See you at lunch tomorrow"})
        self.assertContains(response, "Risk: Low")
        self.assertContains(response, "doesn't mean it is safe")

    def test_invalid_input(self):
        response = self.client.post(self.url, {"channel": "fax", "message": "   "})
        self.assertIsNone(response.context["result"])
        self.assertTrue(response.context["form"].errors["channel"])
        self.assertTrue(response.context["form"].errors["message"])
