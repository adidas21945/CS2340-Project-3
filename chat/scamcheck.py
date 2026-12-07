import re

from django import forms

AVOID = ("FTC: How to avoid a scam", "https://consumer.ftc.gov/articles/how-avoid-scam")
PHISHING = ("FTC: How to recognize and avoid phishing scams", "https://consumer.ftc.gov/articles/how-recognize-and-avoid-phishing-scams")
TEXTS = ("FTC: How to recognize and report spam text messages", "https://consumer.ftc.gov/articles/how-recognize-and-report-spam-text-messages")
PHONE = ("FTC: Phone scams", "https://consumer.ftc.gov/articles/phone-scams")
IMPERSONATOR = ("FTC: Impersonator scams", "https://consumer.ftc.gov/features/pass-it-on/impersonator-scams")
BUSINESS = ("FTC: Business impersonator scams", "https://consumer.ftc.gov/features/pass-it-on/business-impersonator-scams")
GRANDKID = ("FTC: Grandkid and family emergency scams", "https://consumer.ftc.gov/features/pass-it-on/imposter-scams/grandkid-scams")
TECH = ("FTC: Tech support scams", "https://consumer.ftc.gov/articles/how-spot-avoid-and-report-tech-support-scams")
PRIZE = ("FTC: Fake prize, sweepstakes and lottery scams", "https://consumer.ftc.gov/articles/fake-prize-sweepstakes-and-lottery-scams")
ROMANCE = ("FTC: Romance scams", "https://consumer.ftc.gov/articles/what-know-about-romance-scams")
INVEST = ("FTC: Investment scams", "https://consumer.ftc.gov/articles/investment-scams")
GIFT = ("FTC: Gift card scams", "https://consumer.ftc.gov/articles/avoiding-and-reporting-gift-card-scams")
REPORT = ("FTC: Report fraud", "https://reportfraud.ftc.gov/")

CHANNELS = [("text", "Text message"), ("email", "Email"), ("phone", "Phone call"), ("social", "Social media")]

class ScamCheckForm(forms.Form):
    channel = forms.ChoiceField(label="Where did the message come from?", choices=CHANNELS, widget=forms.RadioSelect)
    message = forms.CharField(label="Paste the message or write down what the caller said", max_length=5000, widget=forms.Textarea(attrs={"rows": 8, "placeholder": "e.g. Your account has been suspended. Call 555-123-4567 immediately to verify your identity."}))

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if not message:
            raise forms.ValidationError("Paste the message you want to check.")
        return message

def _p(*words):
    return re.compile(r"\b(" + "|".join(words) + r")\b", re.IGNORECASE)

# (name, patterns, description, source). the type with the most matching words wins, ties go to the first one listed
SCAM_TYPES = [
    ("Government impersonator scam", _p(r"irs", r"social security", r"ssa", r"medicare", r"fbi", r"police", r"sheriff", r"warrant", r"government", r"federal agent", r"tax(es)? owed", r"back taxes"), "Scammers pretend to be from a government agency and say you owe money or are in trouble.", IMPERSONATOR),
    ("Grandkid or family emergency scam", _p(r"grand(son|daughter|ma|pa|mother|father|kid|child)", r"bail", r"jail", r"lawyer", r"attorney", r"accident", r"hospital", r"it'?s me", r"your (son|daughter|nephew|niece)"), "Scammers pretend to be a family member, or someone helping them, who needs money fast for an emergency.", GRANDKID),
    ("Tech support scam", _p(r"virus(es)?", r"malware", r"hacked", r"microsoft", r"apple support", r"windows", r"tech(nical)? support", r"computer", r"pop-?up", r"remote access", r"anydesk", r"teamviewer"), "Scammers say there is a problem with your computer or phone so they can get access to it or get you to pay for a fake fix.", TECH),
    ("Prize, sweepstakes or lottery scam", _p(r"you(?:'ve| have)? won", r"winner", r"prize", r"sweepstakes", r"lottery", r"congratulations", r"claim your", r"processing fee"), "Scammers say you won something but have to pay a fee or share information to collect it.", PRIZE),
    ("Romance scam", _p(r"my love", r"darling", r"sweetheart", r"soulmate", r"deployed", r"oil rig", r"overseas", r"meet you in person", r"plane ticket"), "Scammers build an online relationship and then ask for money.", ROMANCE),
    ("Investment or cryptocurrency scam", _p(r"invest(ment|ing)?", r"guaranteed (returns?|profits?)", r"bitcoin", r"crypto(currency)?", r"trading", r"profits?", r"double your money", r"risk[- ]free"), "Scammers promise big, guaranteed returns to get you to send money.", INVEST),
    ("Business impersonator or account alert scam", _p(r"amazon", r"paypal", r"netflix", r"bank", r"account (has been |was )?(suspended|locked|on hold|compromised)", r"unusual activity", r"suspicious activity", r"verify your (account|identity)", r"usps", r"ups", r"fedex", r"package", r"delivery", r"order"), "Scammers pretend to be a company you know and say there is a problem with your account, order or package.", BUSINESS),
]

# (name, patterns, why it matters, source, serious). serious signs push the risk straight to high
WARNING_SIGNS = [
    ("Asks you to pay in an unusual way", _p(r"gift ?cards?", r"wire (transfer|the money)", r"western union", r"moneygram", r"bitcoin", r"crypto(currency)?", r"zelle", r"venmo", r"cash ?app", r"bitcoin atm", r"cash"), "Scammers often insist you pay with a gift card, wire transfer, payment app or cryptocurrency because that money is hard to get back.", AVOID, True),
    ("Asks for personal or account information", _p(r"social security number", r"ssn", r"password", r"pin", r"verification code", r"one[- ]time code", r"account number", r"routing number", r"date of birth", r"card number", r"login"), "Real organizations will not call, email or text to ask for your personal information like your Social Security, bank account or credit card numbers.", PHISHING, True),
    ("Threatens you", _p(r"arrest(ed)?", r"warrant", r"lawsuit", r"sue", r"deport(ed|ation)?", r"legal action", r"penalty", r"suspended", r"cut off", r"shut off"), "Scammers may threaten to arrest you, sue you, take away your license or cut off a service to scare you into paying.", AVOID, True),
    ("Wants access to your computer or phone", _p(r"remote access", r"anydesk", r"teamviewer", r"install", r"download (this|the) (app|software|program)", r"let me (in|connect|control)"), "Tech support scammers ask for remote access to your computer so they can steal information or money.", TECH, True),
    ("Pressures you to act right away", _p(r"urgent(ly)?", r"immediately", r"right away", r"right now", r"act now", r"as soon as possible", r"asap", r"within \d+ hours", r"today only", r"final notice", r"last chance", r"expires?"), "Scammers want you to act before you have time to think or check their story.", AVOID, False),
    ("Asks you to keep it a secret", _p(r"don'?t tell", r"do not tell", r"keep (this|it) (a )?secret", r"between (us|you and me)", r"don'?t hang up", r"stay on the (line|phone)"), "Scammers often ask you to keep it a secret, especially from family, so no one can warn you.", GRANDKID, False),
    ("Says you won something unexpected", _p(r"you(?:'ve| have)? won", r"winner", r"claim your (prize|reward)", r"free gift", r"congratulations"), "If you have to pay or give information to get a prize, it is a scam.", PRIZE, False),
    ("Includes a link to click", re.compile(r"https?://|www\.|\b[\w-]+\.(com|net|org|co|info|xyz|ly|us|io)\b|\bclick\b|\btap (the|this) link\b", re.IGNORECASE), "Scam messages often include a link to a fake site that steals your information or installs harmful software.", PHISHING, False),
    ("Claims to be from a well-known agency or company", _p(r"irs", r"social security", r"medicare", r"fbi", r"police", r"amazon", r"paypal", r"microsoft", r"apple", r"your bank", r"usps", r"fedex", r"ups"), "Scammers pretend to be from organizations you know to get you to trust them.", IMPERSONATOR, False),
    ("Asks you to call a phone number", re.compile(r"\b(call|contact|dial)\b.{0,40}(\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}|1-?800)", re.IGNORECASE), "Call the organization using a number you know is real, not the number in the message.", PHONE, False),
]

CHANNEL_STEPS = {
    "text": ("Do not reply or tap any links. Forward the text to 7726 (SPAM) and then delete it.", TEXTS),
    "email": ("Do not click links, open attachments or reply. Report it as phishing and then delete it.", PHISHING),
    "phone": ("Hang up. Do not press any buttons. If you are worried, call the organization back using a number you know is real.", PHONE),
    "social": ("Do not reply, click links or send money to someone you only know online. Block and report the account on the site.", AVOID),
}

def _cite(text, source):
    return {"text": text, "source": source[0], "url": source[1]}

def _found(pattern, message):
    return sorted({m.group(0).strip() for m in pattern.finditer(message)}, key=str.lower)

def check_message(channel, message):
    signs = []
    for name, pattern, why, source, serious in WARNING_SIGNS:
        found = _found(pattern, message)
        if found:
            signs.append({**_cite(why, source), "name": name, "found": found[:4], "serious": serious})
    best, best_count = None, 0
    for name, pattern, description, source in SCAM_TYPES:
        count = len(_found(pattern, message))
        if count > best_count:
            best, best_count = {**_cite(description, source), "name": name}, count
    if any(s["serious"] for s in signs) or len(signs) >= 3:
        risk = "high"
    elif signs or best:
        risk = "medium"
    else:
        risk = "low"
    steps = [_cite(*CHANNEL_STEPS[channel])]
    if best and best["url"] == GRANDKID[1]:
        steps.append(_cite("Before doing anything, call your family member directly using a phone number you know is theirs, or check with another relative.", GRANDKID))
    steps.append(_cite("Do not send money, gift cards or cryptocurrency, and do not share personal information. Talk to someone you trust before you act.", AVOID))
    if risk != "low":
        steps.append(_cite("Report the scam to the FTC at ReportFraud.ftc.gov.", REPORT))
    return {"risk": risk, "scam_type": best, "signs": signs, "steps": steps}
