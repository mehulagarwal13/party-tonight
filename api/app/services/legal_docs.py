# ruff: noqa: E501  (legal prose is one long string per clause)
"""The agreements people sign. The server owns the words: the web only displays them.

TEMPLATES, NOT LEGAL ADVICE. A lawyer must review every text below before launch (docs/LEGAL.md).

Each kind has a `version`. Change the words, change the version: everyone must sign again. A
rendered document is plain text (title, version, numbered sections, then the things the person
ticks or chooses), and `sha256` is the hash of exactly that text. The consent record stores both,
so the proof does not depend on this file staying the same.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.core.timewin import IST
from app.models.consent import ConsentKind
from app.models.enums import AlcoholPolicy, CancellationPolicy, FoodOption, VenueType
from app.services.refunds import GUEST_PERCENT

Sections = list[tuple[str, str]]


@dataclass(frozen=True)
class Field:
    """Something the person answers. `check` must be ticked; `choice` must be picked; `text` is
    optional free text."""

    key: str
    label: str
    type: str = "check"  # check | choice | text
    options: tuple[tuple[str, str], ...] = ()  # (value, label) for a choice


@dataclass(frozen=True)
class Facts:
    """What the renderer needs. Party facts are empty for documents that are not about a party."""

    company: str = "Project Party"
    support_email: str = "support@example.com"
    city: str = "[city to be set]"
    title: str = ""
    starts: datetime | None = None
    ends: datetime | None = None
    area: str = ""
    alcohol: AlcoholPolicy = AlcoholPolicy.none
    min_age: int = 18
    capacity: int | None = None
    rules: tuple[str, ...] = ()
    host_name: str = ""
    cancellation: CancellationPolicy = CancellationPolicy.moderate
    price_from_paise: int | None = None
    venue: VenueType | None = None
    food: FoodOption = FoodOption.none


@dataclass(frozen=True)
class Rendered:
    kind: ConsentKind
    version: str
    title: str
    sections: Sections
    fields: tuple[Field, ...]
    text: str
    sha256: str


def _when(d: datetime | None) -> str:
    return d.astimezone(IST).strftime("%a %d %b %Y, %I:%M %p IST") if d else "to be confirmed"


def _rupees(paise: int | None) -> str:
    if paise is None:
        return "the ticket price shown at checkout"
    if paise == 0:
        return "free"
    return f"Rs {paise // 100:,}" + (f".{paise % 100:02d}" if paise % 100 else "")


def refund_lines(policy: CancellationPolicy) -> str:
    """The guest refund table, read from the refund engine so the words can never drift from it."""
    a, b, c = GUEST_PERCENT[policy]
    return (
        f"{a}% of the ticket price back if I cancel 72 hours or more before the start; "
        f"{b}% from 72 to 24 hours before; {c}% in the last 24 hours and after the start. "
        "The platform fee is never refunded when I cancel. If the host cancels, or the platform "
        "cancels the party, I get everything back, including the platform fee."
    )


def _alcohol(f: Facts, who: str) -> str:
    older = (
        f"at least {f.min_age} years old, or the higher legal drinking age where the party is held"
    )
    return {
        AlcoholPolicy.none: "No alcohol is allowed at this party. Nobody may bring, serve or drink it.",
        AlcoholPolicy.byob: (
            "This is bring-your-own. The host does not sell or serve alcohol and none is part of "
            f"the ticket price. {who} may drink only if {older}; alcohol is for my own use, never "
            "for passing on to anyone under age, and I never drink to the point of losing control."
        ),
        AlcoholPolicy.served: (
            f"The host has stated that alcohol is served here under a valid licence or permit. "
            f"The platform has not checked it. {who} may drink only if {older}."
        ),
        AlcoholPolicy.licensed_venue: (
            "This party is held at a venue that holds its own alcohol licence, which the host has "
            f"declared. The platform has not checked it. {who} may drink only if {older}."
        ),
    }[f.alcohol]


# ---- the documents ----


def _terms(f: Facts) -> Sections:
    return [
        (
            "Who we are",
            f"{f.company} runs the Project Party website and app (the Platform). The Platform is an online marketplace. Hosts, who are independent people, list small private parties; guests book seats. We are an intermediary: we do not organise, supervise or attend parties, and we are not a party to the arrangement between a host and a guest.",
        ),
        (
            "Age and accuracy",
            "I am 18 or older. The name, date of birth, phone number, email and photo I give are mine and true. One person, one account.",
        ),
        (
            "Verification",
            "To book or host I will pass the Platform's checks: a live face check against my profile photo, a confirmed phone number and a confirmed email. I agree to these checks and to the Platform using my face data only for them, as the Privacy Policy explains.",
        ),
        (
            "How I behave",
            "I follow the Community Guidelines. No harassment, hate, violence, drugs, unlawful acts, fake listings or fake identities. The Platform may remove content, cancel bookings, suspend or end my account if I break these terms or the law, and may share information with the police or a court where the law requires it.",
        ),
        (
            "Payments and fees",
            "Prices are shown in rupees. Guests pay the ticket price plus a platform fee; hosts pay a commission out of their ticket money. Taxes are added where the law requires. Payments are taken by our payment processor, Razorpay Software Private Limited, whose terms also apply to my payment, and to whom my name, email, phone number, the amount and the booking reference are passed for that purpose. Money is held and paid out as the Host Agreement and the Refund Policy say.",
        ),
        (
            "Safety and alcohol",
            "Parties happen in private places that the Platform has not inspected. Alcohol rules follow the Alcohol Policy and the law of the state where the party is held. I use my own judgement and take care of myself and others.",
        ),
        (
            "My data",
            "The Privacy Policy tells me what is collected, why, for how long and what my rights are. I may withdraw consent for optional uses at any time, and I may ask for my data to be corrected or erased, as the law allows. Signed agreements, payment records and safety records are kept as long as the law or a possible legal claim needs.",
        ),
        (
            "Our responsibility",
            "We act with reasonable care, but we do not promise that a party will happen, be safe or match its description. To the extent the law allows, our total liability to me for anything arising from the Platform is limited to the amount I paid on the booking in question. Nothing in these terms limits liability that the law does not allow to be limited, or my rights as a consumer.",
        ),
        (
            "Changes, law and complaints",
            f"We may change these terms; if we do, I will be asked to accept the new version. Indian law applies. I will first write to the Grievance Officer ({f.support_email}); the Privacy and Grievance pages say how complaints are handled. Disputes that remain are decided by the courts at {f.city}, or by arbitration under the Arbitration and Conciliation Act, 1996, seated at {f.city}, where the Terms of Service page provides for it, and always subject to my right to approach a consumer forum.",
        ),
    ]


def _host_agreement(f: Facts) -> Sections:
    return [
        (
            "Independent host",
            "I host as an independent person. I am not an employee, partner or agent of the Platform. I decide whether to host, what to charge and whom to approve, within the Platform's rules and the law.",
        ),
        (
            "My legal duties",
            "I will follow every law that applies to my party: licences and permissions for alcohol and food, noise and police rules, fire and building safety, music licensing, and any rule of my housing society or landlord. I will not list or hold an unlawful event.",
        ),
        (
            "Honest listing",
            "My photos, address, description, capacity, age limit, alcohol policy and cancellation policy are true. I will not change what guests have already booked except as the Platform allows.",
        ),
        (
            "Guests and their data",
            "I will use guests' names, photos and contact details only to run the party they booked. I will not share them, post them, copy them or message guests for anything else. I will not record or photograph guests without their permission, and I may look at a guest's ID at the door but will never copy, photograph or keep it.",
        ),
        (
            "Money and payouts",
            "Guests pay the Platform. After the party, the Platform pays me the ticket money less its commission and any tax it must deduct (such as tax deducted at source under section 194-O of the Income-tax Act and tax collected at source under the GST law). Payouts wait for a delay after the party, and are held while a report, a chargeback or a missing check-in is open. A new payout account waits out a cooling-off period.",
        ),
        (
            "Taxes",
            "I am responsible for my own taxes on what I earn, including GST if I must be registered. The Platform's tax documents are a record, not tax advice.",
        ),
        (
            "Cancelling",
            "If I cancel, every guest is refunded in full and I receive a strike. Repeat strikes end my right to host.",
        ),
        (
            "Safety",
            "I will keep to my declared capacity, keep exits clear, and keep the party safe for the people I admit. I will ask anyone to leave who is unsafe, underage or unwelcome and will call the police or an ambulance whenever needed. I will report any incident to the Platform quickly.",
        ),
        (
            "Responsibility and indemnity",
            "I am responsible for my party, my venue and my property. To the extent the law allows, I will compensate the Platform and guests for loss caused by my breach of law, my false statements or my negligence, including claims from third parties. The Platform is not liable for what happens at my party.",
        ),
        (
            "Ending and complaints",
            f"The Platform may pause or end my hosting if I break these terms or the law. I can stop hosting after my open parties are done. Complaints go to the Grievance Officer ({f.support_email}). Indian law applies; the courts at {f.city} (or arbitration seated there, where the Terms provide for it) decide what remains.",
        ),
    ]


def _declaration(f: Facts) -> Sections:
    food = {
        FoodOption.none: "No food is offered.",
        FoodOption.snacks: "Snacks are offered.",
        FoodOption.dinner: "Dinner is offered.",
    }[f.food]
    return [
        (
            "This listing",
            f'I am {f.host_name}. I am submitting the party "{f.title}" on {_when(f.starts)} to {_when(f.ends)} in {f.area}, for up to {f.capacity or "an unstated number of"} guests aged {f.min_age} and over. {food}',
        ),
        (
            "Venue permission",
            "I own the venue, or I have written or clear permission from the owner, landlord, housing society or venue manager to hold a gathering of this size and kind, at these hours, and to take paying guests.",
        ),
        (
            "Capacity and fire safety",
            "The venue can safely hold the capacity I declared, with clear exits, working lights, no blocked stairs or doors, and no open flame or hazard that is unsafe for guests. I know where the nearest exit, fire extinguisher and first-aid kit are.",
        ),
        (
            "Alcohol and licence",
            _alcohol(f, "A guest")
            + " I confirm that what I have said about alcohol is true, that I hold every licence or permit the law of my state needs for it, and that I will not sell, serve or hand out alcohol unless I do. I will not serve anyone who is under age or visibly drunk.",
        ),
        (
            "Noise and police",
            "I have checked the local noise limits and any police or local permission that my party needs, and I will get it. I will stop loud music at the legal hour (10 PM in many places) unless I have permission, and I will tell my neighbours.",
        ),
        (
            "Nothing unlawful",
            "There will be no drugs, gambling, weapons, sale of anything unlawful, or any act that breaks the law, and no one will be allowed in who is under the minimum age.",
        ),
        (
            "Accurate listing",
            "Everything in this listing is accurate and not misleading. I will update it if something changes and tell guests about material changes.",
        ),
        (
            "My responsibility",
            "I am responsible for my guests while they are at my venue and for my property. The Platform does not run, supervise or insure my party.",
        ),
        (
            "Indemnity",
            "To the extent the law allows, I will compensate the Platform and the guests for loss, injury, damage, fines and legal costs that arise from my breach of this declaration, my false statements, or my negligence.",
        ),
    ]


def _waiver(f: Facts) -> Sections:
    rules = "; ".join(f.rules) if f.rules else "no extra rules beyond the Community Guidelines"
    return [
        (
            "Who runs this party",
            f'This party, "{f.title}", is organised by {f.host_name} (the host), a private individual. {f.company} is an online platform that lets hosts and guests meet. It does not organise, inspect, supervise or insure the party or the venue.',
        ),
        (
            "The party",
            f"{_when(f.starts)} to {_when(f.ends)}, in {f.area} (the exact address is shown only after booking). Up to {f.capacity or 'a limited number of'} guests. Minimum age {f.min_age}. Ticket from {_rupees(f.price_from_paise)}.",
        ),
        (
            "Risks I accept",
            "I am going to a gathering in a private place. Such gatherings carry risks: crowds, stairs and balconies, hot food or equipment, noise, other guests who have been drinking, and the host's property. I attend by my own choice and at my own risk, to the extent the law allows. Nothing here takes away rights that the law does not allow me to give up, or excuses anyone's gross negligence or wilful harm.",
        ),
        (
            "House rules",
            f"I will follow the host's rules and reasonable instructions: {rules}. I will respect the home and the neighbours, keep noise down when asked, and leave when asked.",
        ),
        ("Alcohol and age", _alcohol(f, "I") + " I will not drive or ride after drinking."),
        (
            "Nothing unlawful",
            "I will not bring or use drugs, weapons or anything unlawful, and I will not harass, touch without consent, threaten or discriminate against anyone.",
        ),
        (
            "Entry and ID",
            "At the door I will show my ticket and a government photo ID. The host or the Platform may refuse entry, or ask me to leave, if I cannot prove my age or identity, am visibly intoxicated or unwell, or break the rules; in those cases my ticket is treated as used and is not refunded.",
        ),
        (
            "Photos and recording",
            "I will not film, record or photograph other guests, or the inside of the home, without their permission, and I will not post such pictures. My own choice about being photographed by the host or the Platform is recorded below and I can change it at the door.",
        ),
        (
            "My own responsibility",
            "I look after myself, my belongings and how I get home. I will tell the host about any medical condition they would need to know in an emergency. If something unsafe or wrong happens, I will report it through the Platform, and I will call the police (112) or an ambulance (108) in an emergency.",
        ),
        ("Cancellation and refund terms I was shown", refund_lines(f.cancellation)),
        (
            "Law and complaints",
            f"Indian law applies. Complaints go to the Grievance Officer ({f.support_email}). This does not take away my right to approach a consumer forum or any court that has jurisdiction; otherwise the courts at {f.city} decide.",
        ),
    ]


_TERMS_FIELDS = (
    Field(
        "accepted_terms",
        "I have read and accept the Terms of Service and the Privacy Policy, and I am 18 or older.",
    ),
)
_HOST_AGREEMENT_FIELDS = (
    Field(
        "independent_host",
        "I host as an independent person and I follow every law that applies to my parties.",
    ),
    Field("payout_terms", "I accept how payouts, holds, fees, commission and tax deductions work."),
    Field("guest_data", "I will use guests' details only to run the party they booked."),
    Field("taxes", "I am responsible for my own taxes."),
    Field("indemnity", "I accept responsibility for my parties and the indemnity above."),
)
_DECLARATION_FIELDS = (
    Field("venue_permission", "I have permission to use this venue for this party."),
    Field("capacity_fire", "The venue is safe for the capacity I declared, with clear exits."),
    Field(
        "alcohol_licence",
        "What I said about alcohol is true and I hold every licence or permit that is needed.",
    ),
    Field(
        "noise_police", "I will follow noise limits and get any police or local permission needed."
    ),
    Field("no_illegal", "Nothing unlawful will happen at this party."),
    Field("accurate_listing", "My listing is accurate and not misleading."),
    Field("responsibility", "I am responsible for my guests and my property."),
    Field("indemnity", "I accept the indemnity above."),
)
_WAIVER_FIELDS = (
    Field("assumption_of_risk", "I understand the risks and attend at my own risk."),
    Field("house_rules", "I will follow the host's rules and conduct rules."),
    Field("alcohol_age", "I meet the age limit and will follow the alcohol rules."),
    Field("id_check", "I will show a government photo ID at the door."),
    Field("no_recording", "I will not record or photograph other guests without permission."),
    Field("personal_responsibility", "I am responsible for myself and my belongings."),
    Field("refund_terms", "I have read the cancellation and refund terms above."),
    Field(
        "photo_consent",
        "Photos of me at this party",
        "choice",
        (("allow", "OK to be in the host's photos"), ("decline", "Please do not photograph me")),
    ),
    Field("emergency_contact", "Emergency contact name and phone (optional)", "text"),
)

DOCS: dict[ConsentKind, tuple[str, str, Callable[[Facts], Sections], tuple[Field, ...]]] = {
    ConsentKind.terms: ("2026-12-06.1", "Terms of Service and Privacy: key terms", _terms, _TERMS_FIELDS),
    ConsentKind.host_agreement: ("2026-12-06.1", "Host Agreement", _host_agreement, _HOST_AGREEMENT_FIELDS),
    ConsentKind.host_party_declaration: ("2026-12-06.1", "Host Declaration for this party", _declaration, _DECLARATION_FIELDS),
    ConsentKind.guest_party_waiver: ("2026-12-06.1", "Guest Consent and Waiver for this party", _waiver, _WAIVER_FIELDS),
}  # fmt: skip
PARTY_KINDS = (ConsentKind.host_party_declaration, ConsentKind.guest_party_waiver)


def version_of(kind: ConsentKind) -> str:
    return DOCS[kind][0]


def render(kind: ConsentKind, facts: Facts) -> Rendered:
    version, title, builder, fields = DOCS[kind]
    sections = builder(facts)
    parts = [title, f"Version {version}"]
    parts += [f"{i}. {h}\n{p}" for i, (h, p) in enumerate(sections, 1)]
    for fd in fields:
        if fd.type == "choice":
            parts.append(f"{fd.label}: " + " / ".join(label for _, label in fd.options))
        else:
            parts.append(("[ ] " if fd.type == "check" else "") + fd.label)
    text = "\n\n".join(parts)
    return Rendered(
        kind, version, title, sections, fields, text, hashlib.sha256(text.encode()).hexdigest()
    )
