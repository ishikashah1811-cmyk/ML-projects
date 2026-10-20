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

FACTS = [
    (f"Value of {WHAT} to all countries", 60000000, "USD", "2024"),
    (f"Value of {WHAT} to all countries", 52000000, "USD", "2023"),
    (f"Net weight of {WHAT} to all countries", 35000000, "kg", "2024"),
    (f"Value of {WHAT} to United Arab Emirates", 21000000, "USD", "2024"),
    (f"Value of {WHAT} to United Kingdom", 9500000, "USD", "2024"),
    (f"Value of {WHAT} to Saudi Arabia", 4200000, "USD", "2024"),
]

DRAFT = {
    "title": "Export Alphonso mangoes to the UAE",
    "steps": [
        {"id": "s1", "title": "Size the market", "kind": "research",
         "description": "Exports of this product from India were {f1}, up from {f2} the year before. "
                        "The United Arab Emirates was the largest buyer at {f4}."},
        {"id": "s2", "title": "Get an Importer-Exporter Code", "kind": "legal", "depends_on": ["s1"],
         "description": "Apply to the Directorate General of Foreign Trade for an Importer-Exporter "
                        "Code, which every Indian exporter needs."},
        {"id": "s3", "title": "Register with APEDA", "kind": "legal", "depends_on": ["s2"],
         "description": "Register with the Agricultural and Processed Food Products Export "
                        "Development Authority, which covers fresh fruit exports."},
        {"id": "s4", "title": "Line up a packhouse", "kind": "logistics", "depends_on": ["s1"],
         "description": "Use an approved packhouse that can sort, grade and treat fruit to the "
                        "standard your buyer's country requires."},
        {"id": "s5", "title": "Plan plant-health paperwork", "kind": "legal", "depends_on": ["s3", "s4"],
         "description": "Book the plant quarantine inspection so each shipment leaves with a "
                        "phytosanitary certificate. Confirm the UAE's current import rules with "
                        "your clearing agent."},
        {"id": "s6", "title": "Price and get paid safely", "kind": "finance", "depends_on": ["s2"],
         "description": "Get quotes for air and sea freight, then set prices that cover them. Use a "
                        "letter of credit or advance payment for first orders."},
        {"id": "s7", "title": "Find first buyers", "kind": "sales", "depends_on": ["s5", "s6"],
         "description": "Approach importers and supermarket buyers in Dubai with a small trial "
                        "shipment. The United Kingdom at {f5} is a second market to test later."},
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
    for label, value, unit, period in FACTS:
        book.add(label=label, value=value, unit=unit, source_name=SOURCE, url=URL,
                 data_period=period, retrieved_at=RETRIEVED)
    plan, report = verify(PlanDraft.model_validate(DRAFT), book.facts, query=QUERY)
    if not report.clean:
        raise SystemExit(f"sample draft did not pass the verifier cleanly:\n{report.summary()}")
    return plan


def main() -> None:
    OUT.write_text(build().model_dump_json(indent=2) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
