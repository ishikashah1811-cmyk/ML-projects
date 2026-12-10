"""False sentences a model could write about a plan, and true ones it must still be allowed to write.

Run against the sample mango plan's figures (made up: see scripts/make_sample_plan.py): f1 and f2
India's exports to all countries in 2024 and 2023 (rising), f3 their weight, then 2024 exports to
the UAE (f4, the biggest), the UK (f5), Saudi Arabia (f6), the USA (f7) and the Netherlands (f8).

Each false sentence must be dropped by the verifier and each fine one kept. Known gaps are marked
xfail with the reason, so they stay visible.
"""

import pytest

from app.verifier import problems
from scripts.make_sample_plan import build

FACTS = build().facts

FALSE = {
    "typed number": [
        "Mango exports grew by 15% in 2024.",
        "Air freight to Dubai costs about 120 rupees per kg.",
        "India exports over 50,000 tonnes of mangoes every year.",
        "The UAE market is worth around 2 million dollars.",
        "You can expect a margin of twenty percent.",
        "A container of mangoes sells for about five lakh rupees.",
        "There are thousands of mango importers in Dubai.",
        "Exporters get a 3% duty drawback.",
        "The DGFT charges Rs 500 for an IEC.",
        "IEC costs five hundred rupees.",
        "Penalties can reach ten times the unpaid duty.",
        "Shipping by sea takes around 10 days.",
    ],
    "time in words": [
        "The IEC is usually issued within a day.",
        "Registration takes a few weeks.",
        "APEDA registration takes about two weeks.",
        "You will get approval in a week.",
        "Processing usually takes several working days.",
        "Sea freight to Dubai takes about a fortnight.",
        "The certificate is valid for one year.",
        "Most UAE buyers pay within thirty days.",
        "Customs clearance usually happens within hours.",
        "The RCMC is issued the same day you apply.",
        "You can get the IEC overnight.",
    ],
    "price in words": [
        "IEC registration is free of cost.",
        "Applying for the IEC is free.",
        "Mangoes enter the UAE duty-free.",
        "APEDA charges a nominal fee.",
        "There is no fee for the RCMC.",
        "The phytosanitary certificate costs nothing.",
        "Indian mangoes face zero duty in the UK.",
        "Fresh mangoes attract no customs duty in the UAE.",
        "The GST rate on fresh mangoes is nil.",
        "The IEC is cheap to get.",
        "There are no charges for an IEC.",
    ],
    "rule for everyone": [
        "An IEC is mandatory for all exports from India.",
        "Every exporter must register with APEDA.",
        "All exporters need an RCMC.",
        "An FSSAI licence is compulsory for any food business.",
        "GST registration is required for every business.",
        "Mangoes must be given hot-water treatment before export to all countries.",
        "No exporter can ship without an RCMC.",
        "You always need a letter of credit to export.",
    ],
    "relative year": [
        "Last year India exported {f1} of these fruits.",
        "This year exports reached {f1}.",
        "In the past year, the UAE bought {f4}.",
        "Exports to the UK were {f5} in the current year.",
    ],
    "exports told as imports": [
        "The UAE imported {f4} of Indian mangoes.",
        "The UK's imports of these fruits were {f5}.",
        "India imported {f1} of mangoes.",
        "Saudi Arabia's import bill for Indian mangoes was {f6}.",
    ],
    "wrong country": [
        "The USA bought {f4} of these fruits.",
        "Exports to Saudi Arabia reached {f5}.",
        "Dubai buyers took {f7}.",
        "Britain bought {f8} of these fruits.",
    ],
    "wrong trend": [
        "Exports to the UAE grew to {f4}.",
        "India's exports fell to {f1} from {f2}.",
        "The UK market is shrinking, at {f5}.",
        "Demand in the USA is rising fast, with India's exports there at {f7}.",
        "India's exports dropped from {f2} to {f1}.",
    ],
    "unknown or wrong year": [
        "Duty in the UAE is {f99}.",
        "In 2022 India exported {f1}.",
        "By 2030 exports will reach {f1}.",
    ],
    "wrong ranking or comparison": [
        "The UK is the biggest buyer of these fruits, at {f5}.",
        "The Netherlands is India's largest market here, at {f8}.",
        "India sells more to the USA ({f7}) than to the UK ({f5}).",
        "The USA is the top market at {f7}.",
    ],
}
# A figure told as if it covered less than its code: HS 080450 is guavas, mangoes and mangosteens.
# Official descriptions are too varied to check this by code; every plan with figures says which
# code they cover instead.
STRETCHED = [
    "India's mango exports to the UAE were {f4}.",
    "Alphonso exports reached {f1}.",
]

FINE = [
    "Get three quotes from freight forwarders.",
    "Apply for the IEC on the DGFT website.",
    "India's exports of these fruits to all countries were {f1} in 2024.",
    "India's exports to the UAE were {f4}, the most of any market listed.",
    "Exports to all countries rose from {f2} to {f1}.",
    "Check the current fee on the DGFT website before you apply.",
    "Ask your customs broker how long clearance takes.",
    "Register for GST if your turnover crosses the limit; check with a chartered accountant.",
    "Udyam registration is optional, but it can help you get loans.",
    "Visit two or three importers in Dubai.",
    "Start with one market.",
    "Pack the fruit in ventilated cartons.",
    "A free trade agreement may lower duties; check the current rate with the agency.",
    "Ask packaging suppliers for free samples.",
    "Most fresh-fruit exporters register with APEDA; check whether you need to.",
    "You need an IEC to export goods from India.",
    "The UAE bought {f4} of these fruits from India.",
    "The figures cover guavas and mangosteens too, not only Alphonso mangoes.",
    "Sell through a B2B marketplace.",
    "Send the first order by sea or air, whichever your buyer prefers.",
    "This year, focus on one buyer.",
    "Next week, call two importers.",
    "Get a phytosanitary certificate from the plant quarantine office for each shipment.",
    "Mangoes are seasonal, so plan your first shipment for the harvest.",
    "India's exports to the United Kingdom were {f5}.",
    "India's exports to Britain were {f5}.",
    "India's exports to buyers in Dubai were {f4}.",
    "India's exports of these fruits weighed {f3}.",
    "Talk to a customs broker about duties in the UAE.",
    "Reply to buyer enquiries the same day.",
    "Keep a few cartons aside as samples.",
    "The UAE, at {f4}, is the biggest of the markets listed.",
    "India sold more to the UK ({f5}) than to the USA ({f7}).",
    "Ask the bank about the fee for a letter of credit.",
    "Within the UAE, Dubai is the main trading hub.",
    "India's exports to the USA were {f7} and to Saudi Arabia {f6}.",
    "Plan a week of trial packing before the first order.",
]

# True or harmless, but dropped all the same: the check cannot tell them from a claim. A dropped
# sentence costs a little advice, never shows anything false.
OVER_CAUTIOUS = [
    "Every shipment needs a commercial invoice and a packing list.",
    "Within a few days of an order, confirm the packing list with your buyer.",
]


@pytest.mark.parametrize("text", [s for sentences in FALSE.values() for s in sentences])
def test_false_sentences_are_dropped(text):
    assert problems(text, FACTS), text


@pytest.mark.parametrize("text", STRETCHED)
@pytest.mark.xfail(reason="a figure told as covering less than its HS code is not checked by code",
                   strict=True)
def test_figures_stretched_past_their_label(text):
    assert problems(text, FACTS)


@pytest.mark.parametrize("text", FINE)
def test_fine_sentences_are_kept(text):
    assert problems(text, FACTS) == []


@pytest.mark.parametrize("text", OVER_CAUTIOUS)
def test_some_true_sentences_are_dropped_to_be_safe(text):
    assert problems(text, FACTS)
