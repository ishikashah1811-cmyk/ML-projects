"""The languages KapexAI writes in: English and Hindi.

The LLM writes the plan and the answers in the user's language. Text that code writes (the
questions, notes, fallbacks and messages) is kept in English in the modules that use it, and
`tr()` gives its Hindi version. Product descriptions and country names come from UN Comtrade's
official lists and stay in English, as do fact labels and the gaps a fetcher reports.
"""

from typing import Literal

Language = Literal["en", "hi"]
DEFAULT_LANGUAGE: Language = "en"

# For the generator and the follow-up answers. The number rule is the same in every language;
# the verifier also deletes Devanagari digits and Hindi words for amounts.
WRITE_IN: dict[Language, str] = {
    "en": "Write in plain English.",
    "hi": (
        "Write every text field in simple, everyday Hindi in Devanagari script, the way people "
        "talk in India, not formal or Sanskrit-heavy Hindi. Address the reader politely as आप, "
        "never तुम or तू: for example, 'आप FSSAI रजिस्ट्रेशन कराएँ।' Use the English word where people "
        "use it (business, online, GST, FSSAI, WhatsApp), written in Devanagari or in Latin "
        "letters. Keep each {fact_id} placeholder exactly as it is, in Latin letters. Never "
        "write a number in any script: no Devanagari digits, and no amount words such as "
        "हज़ार, लाख, करोड़ or प्रतिशत. End each sentence with । or a full stop, and a space."
    ),
}

HINDI: dict[str, str] = {
    # app/intake.py: the questions
    "Where do you want to sell?": "आप कहाँ बेचना चाहते हैं?",
    "In my city or town": "अपने शहर या कस्बे में",
    "Across India (other cities, or online)": "पूरे भारत में (दूसरे शहरों में, या ऑनलाइन)",
    "To other countries (export)": "दूसरे देशों में (निर्यात)",
    "I want to buy from other countries (import)": "दूसरे देशों से माल मँगाना है (आयात)",
    "Which of these is your product?": "इनमें से आपका उत्पाद कौन-सा है?",
    "None of these (we will plan without trade figures)":
        "इनमें से कोई नहीं (हम व्यापार के आँकड़ों के बिना योजना बनाएँगे)",
    "We could not match your product to a trade code. Describe it in a few words, for example "
    "'frozen shrimp' or 'cotton T-shirts'.":
        "हम आपके उत्पाद का व्यापार कोड नहीं ढूँढ पाए। उसे कुछ अंग्रेज़ी शब्दों में बताइए, "
        "जैसे 'frozen shrimp' या 'cotton T-shirts'।",
    "That covers many kinds of goods, and each has its own trade code. Which do you sell? Describe "
    "it in a few words, for example 'silver jewellery' or 'jute bags'.":
        "इसमें कई तरह का सामान आता है, और हर एक का अपना व्यापार कोड है। आप कौन-सा सामान बेचते हैं? उसे कुछ "
        "अंग्रेज़ी शब्दों में बताइए, जैसे 'silver jewellery' या 'jute bags'।",
    "Which country do you want to sell to?": "आप किस देश में बेचना चाहते हैं?",
    "Which country do you want to buy from?": "आप किस देश से खरीदना चाहते हैं?",
    "Not sure yet (we will show the biggest buyers)": "अभी पता नहीं (हम सबसे बड़े खरीदार देश दिखाएँगे)",
    "Not sure yet (we will show the biggest suppliers)": "अभी पता नहीं (हम सबसे बड़े सप्लायर देश दिखाएँगे)",
    # app/reader.py: out of scope
    "KapexAI can't help with this request. It plans legal businesses in India: starting or "
    "growing one in your city, selling across India, or exporting and importing.":
        "इस अनुरोध में KapexAI मदद नहीं कर सकता। यह भारत में कानूनी कारोबार की योजना बनाता है: अपने शहर "
        "में कारोबार शुरू करना या बढ़ाना, पूरे भारत में बेचना, या निर्यात और आयात।",
    "For now KapexAI plans businesses based in India. Tell us about a business in India, and we "
    "can plan selling in your city, across India or abroad.":
        "अभी KapexAI सिर्फ़ भारत में चलने वाले कारोबार की योजना बनाता है। भारत में अपने कारोबार के बारे में "
        "बताइए, हम आपके शहर में, पूरे भारत में या विदेश में बेचने की योजना बना देंगे।",
    # app/planner.py and app/pipeline.py: what could not be found
    "Trade figures for your product (we could not tell which product code it is)":
        "आपके उत्पाद के व्यापार के आँकड़े (हम पता नहीं कर पाए कि उसका उत्पाद कोड कौन-सा है)",
    "Trade figures for your service (UN Comtrade counts goods, not services)":
        "आपकी सेवा के व्यापार के आँकड़े (UN Comtrade सिर्फ़ सामान गिनता है, सेवाएँ नहीं)",
    "Trade figures for India (the official country list could not be loaded)":
        "भारत के व्यापार के आँकड़े (देशों की आधिकारिक सूची लोड नहीं हो पाई)",
    "Live trade figures from UN Comtrade (the request failed; try again later)":
        "UN Comtrade से ताज़ा व्यापार के आँकड़े (अनुरोध नहीं हो पाया; बाद में फिर कोशिश करें)",
    "That can be broader than your product.": "यह कोड आपके उत्पाद से बड़ी श्रेणी का हो सकता है।",
    # app/schemas.py: disclaimers
    "This is business and trade guidance, not tax, customs or legal advice. Confirm exact "
    "duties, licences and compliance details with a qualified professional.":
        "यह कारोबार और व्यापार की सलाह है, टैक्स, कस्टम या कानूनी सलाह नहीं। ड्यूटी, लाइसेंस और नियमों "
        "की सही जानकारी किसी योग्य जानकार से पक्की कर लें।",
    "This is business guidance, not tax or legal advice. Confirm registrations, licences and tax "
    "details with a qualified professional, such as a chartered accountant.":
        "यह कारोबार की सलाह है, टैक्स या कानूनी सलाह नहीं। रजिस्ट्रेशन, लाइसेंस और टैक्स की जानकारी "
        "किसी योग्य जानकार, जैसे चार्टर्ड अकाउंटेंट, से पक्की कर लें।",
    # app/verifier.py: titles used when the model's own title had to go
    "Your action plan": "आपकी कार्य योजना",
    "SWOT analysis": "SWOT विश्लेषण",
    "Porter's Five Forces": "पोर्टर के पाँच बल",
    "PESTEL analysis": "PESTEL विश्लेषण",
    "Market snapshot": "बाज़ार की झलक",
    "Unit economics": "एक यूनिट का हिसाब",
    "Research": "जानकारी जुटाएँ",
    "Make your product": "अपना उत्पाद तैयार करें",
    "Licences and compliance": "लाइसेंस और नियम",
    "Logistics": "माल भेजना",
    "Finance": "पैसा और हिसाब",
    "Sales": "ग्राहक ढूँढें",
    # app/ask.py
    "I can't answer that from the sourced figures in this plan. Try asking it another way, or "
    "check the list of what we could not verify.":
        "इस योजना के स्रोत वाले आँकड़ों से हम इसका जवाब नहीं दे सकते। सवाल दूसरी तरह से पूछकर देखें, या "
        "देखें कि किन बातों की पुष्टि नहीं हो पाई।",
    "I can only answer questions about this plan and your business or trade.":
        "मैं सिर्फ़ इस योजना और आपके कारोबार से जुड़े सवालों के जवाब दे सकता हूँ।",
    # app/main.py: errors
    "The plan generator is unavailable right now. The backend window shows why.":
        "योजना बनाने वाली सेवा अभी उपलब्ध नहीं है। वजह बैकएंड वाली विंडो में दिखेगी।",
    "UN Comtrade could not be reached to look up product and country codes. Try again shortly.":
        "उत्पाद और देशों के कोड देखने के लिए UN Comtrade से संपर्क नहीं हो पाया। थोड़ी देर में फिर कोशिश करें।",
    "We could not produce a verified plan. Please try again.":
        "हम जाँची हुई योजना नहीं बना पाए। कृपया फिर कोशिश करें।",
}


def scope_note(code: str, description: str, language: Language) -> str:
    """Trade figures are for a whole HS code, which can be broader than what the user sells."""
    if language == "hi":
        return f"व्यापार के आँकड़े HS कोड {code}, \"{description}\" के हैं। " + HINDI[BROADER]
    return f"The trade figures are for HS code {code}, \"{description}\". {BROADER}"


BROADER = "That can be broader than your product."


def tr(text: str, language: Language) -> str:
    """`text` in `language`. English text without a Hindi version is returned as it is."""
    return HINDI.get(text, text) if language == "hi" else text
