"""Writes frontend/mocks/sample-plan.json: a sample Plan for building and previewing the UI.

The numbers are made up and the source says so. The plan goes through the real verifier,
so the file always matches the Plan contract. Run from backend/:

    python -m scripts.make_sample_plan
"""

from datetime import datetime, timezone
from pathlib import Path

from app.draft import PlanDraft
from app.fetchers import FactBook
from app.verifier import verify

OUT = Path(__file__).resolve().parents[2] / "frontend" / "mocks" / "sample-plan.json"
SOURCE = "Sample data (made-up numbers)"
URL = "https://example.com/kapexai-sample"
RETRIEVED = datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)
WHAT = "India's exports of guavas, mangoes and mangosteens (HS 080450)"
QUERY = "I want to export Alphonso mangoes from India to Dubai"

ALL = "all countries"
FACTS = [  # label, value, unit, period, partner
    (f"Value of {WHAT} to all countries", 60000000, "USD", "2024", ALL),
    (f"Value of {WHAT} to all countries", 52000000, "USD", "2023", ALL),
    (f"Net weight of {WHAT} to all countries", 35000000, "kg", "2024", ALL),
    (f"Value of {WHAT} to United Arab Emirates", 21000000, "USD", "2024", "United Arab Emirates"),
    (f"Value of {WHAT} to United Kingdom", 9500000, "USD", "2024", "United Kingdom"),
    (f"Value of {WHAT} to Saudi Arabia", 4200000, "USD", "2024", "Saudi Arabia"),
    (f"Value of {WHAT} to USA", 8100000, "USD", "2024", "USA"),
    (f"Value of {WHAT} to Netherlands", 3000000, "USD", "2024", "Netherlands"),
]
FOCUS = "United Arab Emirates"

DRAFT = {
    "title": "Export Alphonso mangoes to the UAE",
    "take": "The Gulf already buys a lot of Indian mangoes, so the buyers are there. "
            "The hard part is getting the fruit there fresh, and making sure you get paid.",
    "take_why": [
        "Alphonso is well known in the Gulf, so you do not have to explain your product.",
        "Dubai is a short flight from Mumbai, so the fruit can arrive fresh.",
        "The paperwork is the slow part for a first export, so start it early.",
    ],
    "summary": "The United Arab Emirates is the biggest buyer of this product from India, at {f4}. "
               "Total exports grew from {f2} to {f1}. Start with your exporter code and APEDA "
               "registration, since every later step needs them.",
    "assessment": {
        "verdict": "promising_if",
        "headline": "Worth pursuing if you can get fruit to Dubai within days of picking, since the "
                    "United Arab Emirates already buys more of it from India than any other country, at {f4}.",
        "reasons": [
            "The registrations you need are standard for Indian fruit exporters, and you can apply "
            "for each of them online.",
            "Dubai is a short flight from Mumbai, so air freight can land the fruit while it is still fresh.",
            "The United Kingdom, at {f5}, gives you a second market if the Gulf gets crowded.",
        ],
        "risks": [
            "Fresh mangoes spoil fast, so a hold-up at the airport or in customs can cost you a whole shipment.",
            "The season is short, and other exporting countries sell into the Gulf at the same time, "
            "which pushes prices down.",
            "First-time exporters often ship on trust and are not paid; insist on a letter of credit "
            "or payment in advance for your first orders.",
        ],
    },
    "steps": [
        {"id": "s1", "title": "Check what buyers want", "kind": "research",
         "description": "Find out which grades and pack sizes buyers want before you buy any fruit. "
                        "India's exports of this product reached {f1}, and the United Arab Emirates "
                        "bought {f4} of it, counting all mangoes, guavas and mangosteens, not only Alphonso.",
         "first_action": "Ask two Dubai fruit importers which mango grades and pack sizes they buy most.",
         "done_when": "You know the grade and season your first buyers want.",
         "needs": ["Importer contacts in Dubai"]},
        {"id": "s2", "title": "Get your exporter code", "kind": "legal", "depends_on": ["s1"],
         "description": "To export goods from India, you need an Importer-Exporter Code from the "
                        "Directorate General of Foreign Trade. You apply for it online.",
         "first_action": "Apply for an Importer-Exporter Code on the DGFT website.",
         "done_when": "You have your Importer-Exporter Code.",
         "needs": ["PAN card", "Bank account in the business name", "DGFT online account"]},
        {"id": "s3", "title": "Register with APEDA", "kind": "legal", "depends_on": ["s2"],
         "description": "Fresh fruit exporters register with the Agricultural and Processed Food "
                        "Products Export Development Authority.",
         "first_action": "Apply for a Registration-cum-Membership Certificate on the APEDA website.",
         "done_when": "You have your APEDA registration certificate.",
         "needs": ["Importer-Exporter Code", "APEDA registration certificate"]},
        {"id": "s4", "title": "Line up a packhouse", "kind": "logistics", "depends_on": ["s1"],
         "description": "Use an approved packhouse that can sort, grade and treat fruit to the "
                        "standard your buyer's country asks for.",
         "first_action": "Call two APEDA-approved packhouses near your farm and ask about their "
                         "treatment and grading.",
         "done_when": "A packhouse has agreed to handle your first shipment.",
         "needs": ["APEDA-approved packhouse"]},
        {"id": "s5", "title": "Get plant-health paperwork", "kind": "legal", "depends_on": ["s3", "s4"],
         "description": "Each shipment needs a phytosanitary certificate from India's plant "
                        "quarantine service. Confirm the UAE's current import rules with your "
                        "clearing agent.",
         "first_action": "Book a plant quarantine inspection for your first lot.",
         "done_when": "Your first lot has its phytosanitary certificate.",
         "needs": ["Phytosanitary certificate", "Clearing agent"]},
        {"id": "s6", "title": "Price and get paid safely", "kind": "finance", "depends_on": ["s2"],
         "description": "Get freight quotes, then set prices that cover them. For first orders, use "
                        "a letter of credit or ask for payment in advance.",
         "first_action": "Ask two freight forwarders for air and sea quotes to Dubai.",
         "done_when": "You have a price list and agreed payment terms.",
         "needs": ["Freight quotes", "Letter of credit"]},
        {"id": "s7", "title": "Find first buyers", "kind": "sales", "depends_on": ["s5", "s6"],
         "description": "Offer importers and supermarket buyers in Dubai a small trial shipment. "
                        "The United Kingdom, at {f5}, is a second market to test later.",
         "first_action": "Send samples and your price list to three Dubai importers.",
         "done_when": "You have a signed order for a trial shipment.",
         "needs": ["Product samples", "Price list"]},
    ],
    "frameworks": [
        {"framework": "swot", "title": "SWOT for mango exports to the UAE", "groups": [
            {"heading": "Strengths", "claims": [
                "Indian mangoes already sell well in the Gulf: the UAE bought {f4}.",
                "Alphonso is a well-known variety with a loyal buyer base."]},
            {"heading": "Weaknesses", "claims": [
                "Fresh mangoes have a short shelf life, so delays cost money."]},
            {"heading": "Opportunities", "claims": [
                "Total exports grew from {f2} to {f1}.",
                "Saudi Arabia at {f6} is a nearby market reachable from the same base."]},
            {"heading": "Threats", "claims": [
                "Other exporting countries compete on price during the same season."]},
        ]},
    ],
    "insufficient_data": [
        "Freight rates from Mumbai to Dubai",
        "Current UAE import duty and documentation rules for fresh mangoes",
    ],
}


def build():
    book = FactBook()
    for label, value, unit, period, partner in FACTS:
        tags = {"source": "sample", "reporter": "India", "flow": "export", "product": "080450",
                "product_name": "Fruit, edible; guavas, mangoes and mangosteens, fresh or dried",
                "measure": "net_weight" if unit == "kg" else "trade_value", "partner": partner}
        if partner == FOCUS:
            tags["focus"] = "yes"
        book.add(label=label, value=value, unit=unit, source_name=SOURCE, url=URL,
                 data_period=period, retrieved_at=RETRIEVED, tags=tags)
    plan, report = verify(PlanDraft.model_validate(DRAFT), book.facts, query=QUERY)
    if not report.clean:
        raise SystemExit(f"sample draft did not pass the verifier cleanly:\n{report.summary()}")
    return plan


def main() -> None:
    OUT.write_text(build().model_dump_json(indent=2) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
