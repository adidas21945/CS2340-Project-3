from django import forms

FTC = "https://consumer.ftc.gov/articles/what-do-if-you-were-scammed"
REPORT = "https://reportfraud.ftc.gov/"

class IncidentForm(forms.Form):
    affected = forms.ChoiceField(label="Who was affected?", choices=[("parent", "My parent or another family member"), ("me", "Me"), ("other", "Someone else")], widget=forms.RadioSelect)
    shared = forms.MultipleChoiceField(label="What was shared? Select all that apply.", choices=[("financial", "Bank or card information"), ("identity", "Social Security number or other identity information"), ("password", "A password or verification code"), ("device", "Access to a computer or phone"), ("none", "None of these or unsure")], widget=forms.CheckboxSelectMultiple)

    def clean_shared(self):
        values = self.cleaned_data["shared"]
        if "none" in values and len(values) > 1:
            raise forms.ValidationError("Select either the items shared or 'None of these or unsure'.")
        return values

class PaymentForm(forms.Form):
    payment = forms.ChoiceField(label="How was money sent?", choices=[("card", "Credit or debit card"), ("bank", "Bank transfer or wire"), ("app", "Payment app"), ("gift", "Gift card"), ("crypto", "Cryptocurrency"), ("cash", "Cash"), ("other", "Another way or unsure"), ("none", "No money was sent")], widget=forms.RadioSelect)
    when = forms.ChoiceField(label="When did it happen?", choices=[("today", "Today"), ("week", "Within the past week"), ("older", "More than a week ago"), ("unknown", "Not sure")], widget=forms.RadioSelect)

PAYMENTS = {
    "card": "Call the card issuer using the number on the card. Report the fraud and ask them to reverse the charge.",
    "bank": "Contact the bank or wire transfer company immediately. Report the fraudulent transfer and ask them to reverse it.",
    "app": "Contact the payment app company immediately, report the fraud, and ask to reverse the payment. If linked to a card or bank account, report it to the bank or card issuer too.",
    "gift": "Call the gift card issuer using the number on the card. Report the scam and ask for a refund. Keep the card and receipt.",
    "crypto": "Contact the cryptocurrency exchange or ATM operator immediately. Report the fraud and ask them to reverse the transaction and refund your money.",
    "cash": "If cash was mailed, contact the U.S. Postal Inspection Service at 1-877-876-2455 or the delivery service immediately to ask about intercepting it.",
    "other": "Contact the company or financial institution used to send the money immediately. Report the fraud and ask whether the payment can be reversed.",
}

def build_plan(incident, payment):
    def step(text, url=FTC, source="FTC: What to do if you were scammed"):
        return {"text": text, "url": url, "source": source}
    now = []
    method = payment["payment"]
    if method in PAYMENTS:
        now.append(step(PAYMENTS[method]))
    now.append(step("Stop communicating with the scammer and do not send more money or information. Contact organizations using a number or website you know is real.", "https://consumer.ftc.gov/articles/how-avoid-scam", "FTC: How to avoid a scam"))
    shared = incident["shared"]
    if "financial" in shared:
        now.append(step("Contact the bank or card issuer using a trusted number. Explain what information was exposed and ask them to secure the account."))
    if "password" in shared:
        now.append(step("Change the exposed password immediately, including anywhere else it was reused. Contact the account provider if you cannot sign in."))
    if "device" in shared:
        now.append(step("Update the device's security software and run a scan. Delete anything the scammer told you to install, and contact a trusted technician if you need help."))
    today = []
    if "identity" in shared:
        today.append(step("Visit IdentityTheft.gov for a personal recovery plan for exposed identity information, including a Social Security number.", "https://www.identitytheft.gov/", "FTC: IdentityTheft.gov"))
    today.append(step("Gather and keep messages, receipts, transaction details, and any case numbers for your reports.", REPORT, "FTC: Report fraud"))
    today.append(step("Report the scam to the FTC at ReportFraud.ftc.gov and follow the guidance provided.", REPORT, "FTC: Report fraud"))
    week = [step("Follow up with the companies you contacted, check affected accounts for unfamiliar activity, and keep records of your communications.")]
    week.append(step("Be alert for anyone promising to recover your money for an upfront fee; that may be another scam.", "https://consumer.ftc.gov/articles/refund-and-recovery-scams", "FTC: Refund and recovery scams"))
    return [("Do now", now), ("Today", today), ("This week", week)]
