# Legal: what we face, what we built, what you must decide

Written 2026-12-06 for the owner. Plain English, ordered by risk.

**Read this first.** I am not a lawyer. Everything here is a working brief to take to one, and every document in the app (`api/app/services/legal_docs.py`, `web/src/features/legal/pages/Legal.tsx`) is a **template**. Indian law moves fast (new criminal codes in 2024, a new Income-tax Act in 2026, the DPDP Rules phasing in); where I am unsure of a section number, a rate or a date I say so. Do not launch until a lawyer has read the documents in section 12 and a chartered accountant has read section 7.

How to read the risk labels: **RED** can end the company or put a founder in front of a court. **AMBER** is expensive or embarrassing and fixable. **GREEN** is housekeeping.

---

## 0. The ten decisions only you can make

1. **Do we hold guest money ourselves?** Today the code collects into one Razorpay account and pays hosts later. Holding other people's money and paying it onward is payment aggregation, which needs an RBI authorisation we do not have (RED, section 6). Choose Razorpay **Route** (Razorpay holds, we never do), or get a lawyer's written opinion that our structure is exempt.
2. **Minimum age for "bring your own".** The code uses 21. The legal drinking age is 25 in Delhi, Maharashtra (liquor), Punjab and others, and 23 in Kerala (AMBER-RED, section 4). I recommend 25 everywhere at launch, or an age by state.
3. **Are our parties "public events"?** Ticketed, advertised to strangers, booked by anyone: a regulator, a society or a court will likely call them public events, which brings police permission, music licences, fire rules and sometimes entertainment tax (RED, section 5). Decide the line: small private gatherings only, or an events business with the paperwork.
4. **Who is the company?** Private limited company, registered office, directors, GSTIN. Every legal page has bracketed blanks for it (section 11).
5. **Who is the grievance officer?** A real, named, India-resident employee with a working email. The law requires one and requires the details to be public (section 1).
6. **Which city for courts and arbitration?** `LEGAL_CITY` in the server settings and `CITY` in `Legal.tsx`. Pick where you can actually afford to litigate (section 9).
7. **Do we accept the "intermediary" label and live with it?** It gives protection for what hosts and guests post, not for what we say ("verified") or do (take payments). Decide how hard to push it and how much of the rest to insure (section 1).
8. **Insurance.** Event or public-liability cover for hosted parties, cyber liability, and professional indemnity. Without it, one serious injury is an existential event (section 11).
9. **Data retention and face data.** I wrote retention periods into the privacy page (8 years money, 3 years agreements, 90 days logs, and so on). Approve them, then we build the purge jobs, which do not exist yet (section 3).
10. **How strict on hosts who serve alcohol?** We do not check licences. Either require uploading the licence or event permit for any listing that says "served" (my recommendation), or ban "served" at launch and allow only no-alcohol and BYOB (section 4).

---

## 1. Our legal position: an intermediary, with limits (RED)

**The law.** Section 79 of the Information Technology Act, 2000 protects an "intermediary" from liability for third-party information it hosts or transmits, if it only provides the platform, does not pick or change what is posted, follows due diligence, and removes unlawful content quickly once a court or the government tells it to. The Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021 set the due diligence. The Supreme Court (Shreya Singhal, 2015) read "actual knowledge" to mean a court order or a government notification, not any complaint.

**What the 2021 Rules ask of us** (rule numbers from memory; the lawyer will confirm):

- Publish rules, a privacy policy and a user agreement, and tell users not to post unlawful content. Done in the Terms, Privacy, Community Guidelines pages.
- Tell users of the rules at sign-up and at least once a year. Sign-up records acceptance. **Not done:** the yearly reminder (an email once a year).
- Take down content on a court order or a government notice **within 36 hours**. We have a takedown tool but no clock. **Not done:** a tracked queue with a deadline.
- Publish the **grievance officer's** name and contact, acknowledge a complaint **within 24 hours** and resolve it **within 15 days**. Content that shows a person in a private or intimate way without consent must be removed **within 24 hours** of the complaint. The Grievance page and the Terms now promise exactly these times; the owner must be able to keep them.
- Help government agencies within **72 hours** of a lawful written request, and keep information about a removed account for **180 days**.

**Where the label does not protect us (be honest about this).**

- Safe harbour covers *their* content (listings, messages, photos). It does not cover *our own statements* ("verified", "safe"), our own services (taking money, running refunds and payouts), or promises we make in the app. If we say a host is verified and they are not, that is on us.
- A marketplace that sets fees, takes commission, verifies people, holds payouts and decides refunds looks like more than a passive host. A court or a consumer commission can treat us as the organiser or as a service provider. The more we control, the weaker the label. Every safety feature we add helps users and slightly weakens the "we are just a notice board" story. That is the right trade, but it means insurance matters.
- Safe harbour is lost if we fail due diligence or ignore a takedown order. It does not protect against consumer law, tax law or the payment rules.

**What we built:** an intermediary-style user agreement signed and stored at sign-up (`terms`), report buttons, a takedown that also refunds guests, suspensions, an audit log of every admin action, and legal pages that say plainly that the host runs the party.

**What no software removes:** a court deciding that we are in practice the organiser.

## 2. Consumer protection and e-commerce (AMBER)

**The Consumer Protection (E-Commerce) Rules, 2020** apply to a "marketplace e-commerce entity" selling goods or services. We almost certainly are one. They ask for: seller details shown to the consumer (name, address, contact; GSTIN), a grievance officer who acknowledges within 48 hours and resolves within a month (our 24 hours and 15 days is stricter), the total price with all charges before payment, clear cancellation and refund terms before purchase, no unfair trade practice, no fake or paid reviews presented as genuine, and no one-sided cancellation charges (a consumer who cancels may not be charged unless the seller or platform is charged when it cancels).

- The Grievance page has a "Seller details for consumers" block. **Owner: fill company name, address, GSTIN.**
- The checkout shows the ticket, discount, platform fee and total before payment (`CheckoutPage`, `PricePanel`). Good.
- The refund policy is shown on the party page, repeated in the waiver the guest signs, and matches the refund engine exactly (section 10). Hosts who cancel refund 100% **and get a strike**, which is our answer to the "one-sided cancellation charges" point. A lawyer should look at whether the non-refundable platform fee on guest cancellation is defensible. Keep the fee small and clearly disclosed.
- **Unfair contract terms** (Consumer Protection Act, 2019, section 2(46)): a consumer commission can strike down clauses that are one-sided. Our liability cap, the arbitration clause and the waiver are the likeliest targets (section 9). We drafted them narrower than usual on purpose.
- **Dark patterns** (CCPA guidelines, 2023): no pre-ticked boxes, no hidden fees, no false urgency, no confirm-shaming. The signing sheet starts with every box unticked, the hold timer on checkout is a real hold, the fee is shown before payment. Keep it that way.

## 3. Electronic contracts: will a click and a typed name hold up? (AMBER)

**The law.** Section 10A of the IT Act says a contract made by electronic means is not void just because it is electronic. The Indian Contract Act, 1872 needs offer, acceptance, consideration, capacity and a lawful object; it does not need a handwritten signature. A typed name is **not** a "secure electronic signature" under section 3A of the IT Act (that means Aadhaar e-Sign or another prescribed method), but it does not have to be: its job is to show intent to agree. Courts look at whether the person had clear notice of the terms, did a clear act to accept, and whether you can prove all of it.

**What makes click-through enforceable, and what we do.**

| Test | What the app does |
|---|---|
| Clear notice of the terms | Full text shown in a full-screen sheet, in numbered sections; the button stays disabled until the person has scrolled to the end |
| Affirmative act | Every required box starts unticked and must be ticked; a typed full name that must match the account name (case and spaces ignored) |
| Exactly what they saw | The server renders the text, sends a version and a SHA-256 hash; the signature carries both back; a different version or hash is refused (`stale_document`) |
| Provable later | `consent_records` stores the **full rendered text**, its hash, the version, the signed name, the time (server clock), IP address and browser (read by the server, never the client), the boxes ticked and the choices made |
| No rewriting history | Append-only: the database refuses updates and deletes of a record; a unique key makes signing the same text twice a no-op |
| Re-sign on change | New version, or a different party rule/price/policy, means a different hash, which means the guest signs again before booking or paying |
| Capacity | 18+ gate at sign-up; a contract with a minor is void in India, so the age gate and DOB are not optional |

**Rules for evidence.** Electronic records are admitted under section 63 of the Bharatiya Sakshya Adhiniyam, 2023 (which replaced section 65B of the Evidence Act from 1 July 2024) with a certificate about how the record was produced. **Not done:** a one-click "evidence pack" that prints the record plus that certificate. The admin Agreements tab and the "print or save as PDF" page give you the facts; a lawyer must make the certificate.

**Stamp duty.** Under the Indian Stamp Act and state laws, an unstamped agreement can be refused in court until duty and penalty are paid. Whether a click-through waiver is an "instrument" that needs stamping is unsettled and varies by state. Ask the lawyer. It is a reason to keep the host agreement as a proper, stamped, once-per-host document if the lawyer says so.

**A waiver is not a shield.** An Indian court is unlikely to let anyone contract out of liability for death or injury caused by their own negligence or wilful harm, or out of statutory rights. Our waiver is drafted as: notice of the risks, acceptance of ordinary risk, agreement to the rules, and proof that the guest knew the party was a private gathering run by the host. Its main value is as **evidence** (the guest was told about the alcohol rules, the ID check, the refund terms) and to make the host, not us, the obvious defendant.

**What the stored data looks like in a dispute.** Admin console, Look up, Agreements: find by person, party or booking, see the exact text, hash, IP, browser, name typed and time. Every look is written to the audit log.

## 4. Alcohol, age and minors (RED)

**The law is state law.** Each state has an Excise Act and rules. The common shape: selling or serving alcohol needs a licence or a one-day permit; drinking in a private home is generally fine for adults of the legal age, within possession limits; the legal drinking age differs by state. My understanding (verify with a lawyer; it changes): 18 in a few states and territories; 21 in several (Karnataka, Telangana, Rajasthan for beer, others); **25 in Delhi, Punjab, Haryana (liquor), Maharashtra (liquor; 21 for beer), Uttar Pradesh in practice for bars**; **23 in Kerala**; dry or partly dry: Gujarat, Bihar, Nagaland, Mizoram (rules change), Lakshadweep, Manipur (partly).

**What decides whether a host needs a licence.**

- Guests bring their own, host sells nothing, ticket price buys no drink: generally a private-home gathering (still subject to age, possession limits and, in dry states, a ban).
- The host supplies alcohol and the ticket price (or any cash, "contribution", token) pays for it: that is **selling alcohol**, which needs a licence. Calling it a "donation" does not help.
- A licensed venue (a bar, a club, a hotel) holds its own licence; the host must still say so truthfully.

**What the code does today** (`api/app/services/party_rules.py`): no alcohol means 18+; BYOB means 21+; served and licensed venue mean 25+. A host cannot set a lower age than that. A listing with alcohol after 1 AM gets a "check your noise rules" warning.

**Gaps (be honest):**

- **BYOB at 21 is unlawful for guests aged 21 to 24 in Delhi, Maharashtra, Punjab and others, and 21 to 22 in Kerala.** Raise it to 25 for BYOB platform-wide at launch (a one-line change in `MIN_AGE_FOR`, plus its tests; I left it because it is the owner's call and it affects other agents' tests). Better later: look up the age by the party's state.
- We do not check any licence. The `served` and `licensed_venue` options are the host's word. The waiver and the declaration both say so in plain words ("the platform has not checked it"). Recommendation: for `served`, require an uploaded licence or event permit before approval, reviewed by an admin.
- We cannot stop a host selling alcohol outside the app. The host declaration is signed per listing and the host agreement forbids it; the remedy is takedown, suspension, and cooperation with the police.
- The host checks ID at the door. We never collect ID numbers or Aadhaar (a private company must not ask for an Aadhaar number without authority). The host agreement forbids copying or photographing an ID.

**Minors.** The whole platform is 18+. Age is a declared date of birth; the face check proves a real person is behind the photo, not their age. If a minor gets in (a parent's phone, a fake date of birth), the contract is void, and a minor at a party serving alcohol is the worst-case incident. Mitigations: 18+ gate, door ID check, a host declaration that nobody under the age limit will be admitted, a policy to close any account found to belong to a minor. If sexual offences against a child are ever reported to us, reporting to the police is mandatory under the POCSO Act: put that in the incident playbook (section 13) and train whoever answers support.

## 5. Gatherings: noise, police, fire, music, food, "public" events (RED)

**Private versus public.** A birthday at home is private. A party advertised on an app, with a ticket price, open to strangers, is very likely a **public event** in the eyes of the police, a housing society and a court. That matters because:

- **Police and entertainment permission.** Many states and cities need police permission or an entertainment/event licence for public gatherings or music events, and some charge entertainment tax (Maharashtra Police Act, Delhi and Karnataka rules; I am not certain of the exact provisions). Our host declaration makes the host state they have any needed permission, and the listing editor warns after 1 AM. **We do not verify permissions.** Decision: either say "private gatherings of up to N people only, no permits needed" and enforce size caps, or build an events process.
- **Noise.** The Noise Pollution (Regulation and Control) Rules, 2000 set day and night limits by zone (residential night limit 45 dB) and restrict loudspeakers and amplified music between 10 PM and 6 AM without permission. A neighbour's phone call to the police is the commonest way a party ends. The declaration, safety policy and the late-night warning address this; the host signs that they will stop at the legal hour.
- **Fire and capacity.** The National Building Code and state fire laws set occupancy limits for assembly use; a flat or terrace is not designed for 30 people dancing. The host declaration includes capacity and fire safety, and first-time hosts are capped at 30 guests (`FIRST_TIME_CAP`), others at 150 (`MAX_CAPACITY`). **150 on a private terrace is a large risk.** I would lower the overall cap until you have insurance and a view on permits.
- **Housing society and tenancy.** Commercial use of a residential flat usually breaks society bye-laws and many leases. The declaration makes the host confirm permission. Expect society complaints; they are the most likely real-world friction.
- **Music licensing.** Playing recorded music to the public needs licences from **PPL** (sound recordings) and **IPRS** (musical works and lyrics); live performance needs IPRS. A private home gathering is generally not "public"; a ticketed, advertised party likely is. The Safety Policy tells hosts. Decision: ask PPL and IPRS for a quote for a platform-level or per-event licence; it is cheap compared with an injunction.
- **Food.** A host who sells food (the ticket includes a dinner) is a food business operator and needs FSSAI registration or a licence, depending on turnover. The declaration does not cover this specifically; the safety policy does not either. **Add one line** to the host agreement when the lawyer reviews it. Snacks given free are lower risk.

## 6. Payments: RBI payment aggregator rules and Razorpay (RED)

**The rule.** Under the RBI's payment aggregator guidelines (2020, restated in a 2025 master direction), a business that collects customers' money on behalf of merchants and pays it on later, for a fee, is a **payment aggregator** and needs RBI authorisation, with a large minimum net worth and an escrow arrangement. A marketplace that takes guests' money into its own account and pays hosts days later is doing exactly that.

**What our code does.** One platform account (Razorpay's settlement into our current account), a ledger, release rules, then payouts to hosts. See `docs/MONEY-FLOW.md`, which already flags this. **My honest reading:** with `PAYOUT_PROVIDER=razorpayx` (money in *our* account, we pay out) we are the aggregator. With `route` (Razorpay Route: Razorpay holds the host share and settles to the host's linked account on a schedule or on our instruction) Razorpay is the licensed aggregator and we are the merchant that instructs it. That is the safe design.

**Confirm with Razorpay (pre-launch checklist item, section 11):**

1. Is Route (or another marketplace/split product) the right way to hold guest money until a party ends and then pay hosts, and does it need approval for an events marketplace? Can settlement be put on hold per transfer until a date we set?
2. What KYC does each host need as a "linked account" (PAN, bank account, business type)? Does Route pay to UPI ids, or only bank accounts? Our host onboarding collects a UPI id today.
3. Is RazorpayX acceptable for paying hosts from our own balance, or is that the aggregation they would refuse? (Get this in writing.)
4. Is **event ticketing** and, separately, **a listing that mentions alcohol**, an allowed or restricted business category for our account? Many payment providers restrict alcohol; a host who sells alcohol through our checkout could get our account frozen.
5. **Refund timelines:** a card refund usually takes 5 to 7 business days to reach the customer's bank; UPI is faster. Do refunds need balance in the account if the original payment is already settled? (Operationally important: a refund after settlement can fail if the balance is low.)
6. **Chargebacks:** how long do we have to respond (usually days, not weeks), what evidence do they want (the signed waiver and the check-in record help), and are fees and the amount debited when we lose? Our payout hold on an open chargeback exists; clawing back an already-sent payout is manual.
7. Razorpay's merchant terms apply to us and, through our checkout, to our guests; check the data processing terms (we pass the guest's name, email, phone, amount and booking reference; we never see card or UPI details) and that settlement, TDS/TCS handling and invoicing are as we assume.

The privacy policy names **Razorpay Software Private Limited** as our payment processor and states what data it receives. The terms say Razorpay's terms also apply to a payment, and the refund policy now says "5 to 7 business days for a card refund".

## 7. Tax (AMBER, needs a chartered accountant)

I am confident about the structure and not about the current rates and section numbers, because the **Income-tax Act, 2025** replaced the 1961 Act from 1 April 2026 and renumbered the TDS sections. Treat all numbers as questions for the CA.

- **GST on our own income.** The platform fee and the commission are our income: 18% GST once we are registered. **We will need to register anyway** because an e-commerce operator that collects tax at source must register. Receipts show our GSTIN once `INVOICE_GSTIN` is set. Decision: are the fees shown to people inclusive or exclusive of GST? (`docs/MONEY-FLOW.md` flags the same.)
- **GST on what hosts sell.** A host's ticket is a supply of a service (admission to an event or access to a venue). Whether it is taxable, at what rate and who must register depends on turnover (the small-supplier threshold) and how the event is classified. An exemption lets small service suppliers selling through an e-commerce operator avoid compulsory registration, which I believe still applies; the CA must confirm.
- **TCS under section 52 of the CGST Act** (tax collected at source by an e-commerce operator, I believe 0.5% of net taxable supplies made through us, filed monthly in GSTR-8). We must collect it on hosts' taxable supplies and file. **Not built.** The ledger has a `tds_withheld` account but no `tcs` account.
- **TDS on e-commerce participants** (section 194-O of the old Act: a small percentage of the gross amount paid to a participant, with an exemption for small individual sellers who have a PAN; renumbered and possibly changed in the 2025 Act). The app has `tds_bps` (default 0) and withholds that share at payout and shows it on the host statement. **The app records TDS; it does not pay it to the government or file the return.** Ask the CA whether it applies to us and the rate. Collect each host's PAN: **not built**; without it a higher rate may apply.
- **Platform fee refunds and GST:** a non-refundable fee that has GST on it needs the right credit-note handling. Ask the CA.
- **Income tax for hosts:** their problem, but the host agreement and the statements tell them it is theirs.

## 8. Personal data: the DPDP Act and what we hold (AMBER-RED)

**The law.** The Digital Personal Data Protection Act, 2023 and the DPDP Rules (notified in November 2025, with obligations switching on in phases; I believe most land around mid-2027; the lawyer should confirm dates). Until the relevant parts commence, the older IT (Reasonable Security Practices and Sensitive Personal Data) Rules, 2011 still apply, and they treat **biometric data** as sensitive personal data needing written (electronic is fine) consent for a stated purpose.

**What the Act asks for, and where we stand.**

| Duty | Status |
|---|---|
| Clear notice listing each purpose, in plain language, before or with the consent request | The privacy page lists data, purposes, recipients, retention and rights. Sign-up links it; the signed `terms` record carries the version |
| Free, specific, informed, unambiguous, affirmative consent; withdrawing as easy as giving | Unticked box at sign-up. Optional items (push alerts, photo choice at a party) are separate choices. **Not built:** a "withdraw consent" screen beyond account deletion and the notification switches |
| Purpose limitation and data minimisation | We collect no ID numbers; the face signature is used only for verification. The host agreement limits what hosts do with guest details |
| Children: verifiable parental consent for under 18, and no tracking | We are 18+ only. Policy: close the account if a minor is found |
| Retention: erase when the purpose is served unless the law requires keeping it | **Policy written, jobs not built.** There is no automatic purge. Account deletion erases the profile, face signature and so on and keeps records we must keep. Build a nightly purge for messages (12 months), logs (90 days), and agreements (3 years after) |
| Reasonable security safeguards | Hashed passwords, tokens, private file store, audit log, rate limits |
| **Breach: tell the Data Protection Board and every affected person** | Playbook in section 13. No automated detection |
| Rights: access, correction, erasure, grievance, nominate someone | Download-my-data and delete-my-account exist; the grievance officer handles the rest |
| Significant Data Fiduciary extras (audits, DPO) | Probably not us at the start; appoint a named privacy contact anyway |

**Face data (treat as the most sensitive thing we hold).** The live photos are checked in memory and deleted; a numeric face signature of each verified person is kept to stop duplicate accounts; a doubtful case puts a selfie in front of an admin and it is deleted when decided (`docs/TRUST-AND-FRAUD.md`). The DPDP Act has no "sensitive data" class, but a leaked face template cannot be changed like a password, and the old 2011 rules do class biometrics as sensitive. Keep: explicit consent text (the verification step should show a short, specific consent line before the camera opens: **not built**, add it), never share the template, encrypt it at rest, erase on deletion (done), and do not use it for anything else.

**Other things we hold:** name, email, phone, date of birth, photo, messages, addresses, the guests' names a host sees, the host's UPI id, IP addresses and browsers in agreements. The consent records keep the signed name, IP and browser for the proof period even after account deletion; the privacy page says so.

**Who else receives it:** Razorpay (name, email, phone, amount, booking reference), the email, SMS and push providers, our hosting provider. Fill the hosting provider and country in the privacy page. Cross-border transfer is permitted by the Act except to countries the government lists; ask the lawyer to confirm where the servers sit.

**Photos and recordings at parties.** Guests choose "OK to be in the host's photos" or "please don't photograph me" when they sign the waiver; they promise not to record others without permission. **The choice is recorded but not yet shown to the host.** Add the flag to the host's guest list. Taking pictures of someone in a private moment without consent can be a crime (voyeurism under the Bharatiya Nyaya Sanhita, 2023; section 66E of the IT Act). Hosts must disclose any CCTV or recording at the party; add this to the host declaration at the next review.

## 9. Disputes: liability, indemnity, arbitration, jurisdiction, force majeure (AMBER)

- **Host liability versus ours.** The host is the occupier and organiser: the first defendant in an injury or a licence case. We can still be named, and a court may ask what we knew and what we did about reports. The best defences are: we never held ourselves out as the organiser, we verified people as promised, we acted on every report, and the host signed the declaration and agreement. All of that is stored.
- **Indemnities** (host to us and to guests; guest to us and the host in the waiver): enforceable in principle for losses caused by the other party's breach. Narrow ones (breach, false statement, negligence) hold up better than "everything". Ours are narrow and say "to the extent the law allows".
- **Limitation of liability** (Terms: capped at the amount the user paid): reasonable for money; it will not shield us from a statutory duty, gross negligence or personal injury caused by us. A consumer commission may refuse it.
- **Arbitration.** The Arbitration and Conciliation Act, 1996 lets us require arbitration with a seat in a city and a sole arbitrator. Realistically: (1) a consumer can still go to a consumer commission, whatever the clause says (the Supreme Court has held that consumer remedies are additional); (2) a consumer may file where they live, so "exclusive jurisdiction" cannot bind them; (3) for small bookings, arbitration costs more than the claim, so in practice we will mediate or refund. The clause is mostly useful for hosts (business disputes) and for the rare large claim. Get the lawyer to choose the seat and whether to name an institution or use a sole arbitrator.
- **Force majeure.** Natural events, curfews, government orders, a police shutdown, a host's sudden illness. India has no statute for it; the Contract Act's frustration rule (section 56) and our contract decide. Policy in practice: if a party is cancelled for any such reason, the guest gets everything back (the host-cancel and admin refund paths both refund 100%, including the fee). The terms do not promise more than that.
- **Limitation periods.** The usual time to sue on a contract or for personal injury is three years (longer for minors, who get time after turning 18). That is why signed agreements and safety records are kept for **three years after** the party or the account, whichever is later, and longer while a claim is open.

## 10. Refund policy versus the refund engine (checked)

I read `api/app/services/refunds.py` and compared it to every place we state the policy.

- **Guest cancels:** share of the **ticket** by policy and notice: flexible 100/100/50, moderate 100/50/0, strict 50/0/0 percent for "72 hours or more / 24 to 72 hours / under 24 hours" (exactly 72 hours counts as the better window; after the start, nothing). The platform fee is **never** refunded. Rounding is half-up in paise.
- **Host cancels, or an admin refunds:** 100% of ticket and fee.
- **Transferred ticket:** the new owner gets nothing on cancel (a transfer cannot be used to turn a gift into cash).
- **Late payment after the hold expired:** full refund (duplicate or late payments).
- The Refund Policy page, the waiver text (`refund_lines()` reads the table straight from `GUEST_PERCENT`, so it cannot drift) and the party page agree. The old copy had one gap: the flexible description said "up to 24 hours before" and "within 24 hours"; it is now worded as the engine behaves.
- Policy points the engine does not implement but the policy page now states: refusal of entry for lack of ID, underage or intoxication is a used ticket with no refund (an admin can still refund by hand; the audit log records it).
- Card refunds reach the bank in 5 to 7 business days (Razorpay's and the bank's timing, not ours).

## 11. Pre-launch checklist

**Company and tax**

- [ ] Incorporate a private limited company (two directors, registered office); PAN, TAN; current account
- [ ] Register for GST (e-commerce operator; TCS under section 52, monthly GSTR-8); decide GST-inclusive or exclusive pricing; issue proper tax invoices
- [ ] Shop and establishment registration, professional tax, Udyam if you want it; DPIIT startup recognition if eligible
- [ ] Chartered accountant: TDS/TCS, GST on host ticket sales, the 2025 Income-tax Act renumbering, platform-fee credit notes
- [ ] Collect each host's PAN (not built)

**Named people**

- [ ] **Grievance officer** (named, India-resident, working email, hours): fill the Grievance page; promise 24 hours / 15 days only if someone will keep it
- [ ] **Privacy contact / data protection officer**; CERT-In point of contact
- [ ] Internal Committee under the POSH Act for our own staff if we have 10 or more (POSH does not cover guests at parties; community guidelines and the reporting duty do)

**Confirm with Razorpay** (written answers; section 6)

- [ ] Route (or other marketplace product) versus RazorpayX for holding and paying out host money; does either need an approval
- [ ] Whether we, as a marketplace holding funds, need our own RBI authorisation under each choice
- [ ] Host KYC requirements for linked accounts; UPI id versus bank account payouts
- [ ] Allowed business category for event ticketing; treatment of listings that mention alcohol
- [ ] Card refund timelines (5 to 7 business days) and refunds after settlement; balance requirements
- [ ] Chargeback response window, evidence they accept, fees on loss
- [ ] Data processing terms; settlement schedule; TDS/TCS handling

**Insurance (get quotes)**

- [ ] Event or public-liability cover for hosted parties (ask whether a host can be covered per event, or whether we hold a master policy)
- [ ] Cyber liability and data breach response
- [ ] Professional indemnity (errors and omissions); directors and officers

**Brand and IP**

- [ ] Trademark search and filing for "Project Party" (classes 35, 41, 42); domain; app store names
- [ ] IP assignment from founders and contractors; music licensing (PPL, IPRS) quote

**Lawyer review items (the list to hand over)**

1. The four signed documents: `terms`, `host_agreement`, `host_party_declaration`, `guest_party_waiver` (text in `legal_docs.py`; print them with `GET /legal/documents/<kind>`)
2. The website pages: terms, privacy, community, alcohol, safety, refunds, host agreement, grievance (`Legal.tsx`)
3. The liability cap, indemnities, waiver, arbitration clause, jurisdiction city
4. Whether a stamped host agreement is needed; stamp duty on click-through
5. Intermediary status and the exact IT Rules timelines
6. Payment aggregator position (section 6) in writing
7. Alcohol age and licence rules for each state we launch in; whether "served" needs an uploaded licence
8. Public versus private event line; police and entertainment permission in the launch cities
9. DPDP consent and notice wording; the face-data consent; retention periods; cross-border transfer
10. GST and TCS/TDS treatment (with the CA)
11. Insurance wording; how to describe verification without overpromising

## 12. Risk register: what we built to reduce it

| Risk | Rating | What we built | What remains |
|---|---|---|---|
| Guest injured at a party | RED | Capacity caps; host declaration (venue, capacity, fire); waiver (risk, rules); late-night warning; reports with priority; payout hold while a report is open | We do not inspect venues. Insurance; lower the 150 cap |
| Assault or harassment allegation | RED | Face-verified accounts; reports and blocks; admin suspend; takedown that refunds; community rules and a signed conduct clause; audit log | Cannot prevent it. Playbook; a trained person on call; police cooperation |
| Underage drinking | RED | 18+ gate; party age limits tied to the alcohol policy; door ID check in the waiver; host declaration | BYOB set to 21 is below several states' law: set 25. Age is self-declared |
| Host sells alcohol without a licence | RED | Host declaration states the licence; the policy forbids sale; listing text; takedown | We do not verify licences; require upload for "served" |
| Police stop or raid; noise complaints | AMBER | Declaration (noise, police permission); late-night warning; safety policy | Permissions unverified; "public event" risk |
| Fire or overcrowding | AMBER-RED | Capacity declaration; caps; first-time host cap of 30 | No inspection; lower the top cap |
| We are treated as a payment aggregator | RED | Money flow documented; adapter shaped for a marketplace product | Choose Route and get it in writing; do not go live on `razorpayx` holding funds |
| Tax non-compliance (GST, TCS, TDS) | AMBER | TDS recording and host statement; ledger; receipts with GSTIN | TCS and filing not built; CA decision; PAN collection |
| Fake listing or scam host | AMBER | Verified hosts, first-time-host review and cap, address hidden until booking, payout hold, reports, strikes | Determined fraud with a stolen face |
| Data breach | RED | Hashed passwords, private files, audit log, rate limits, minimal data (no ID numbers) | Playbook; cyber insurance; no breach detection; no purge jobs |
| Misuse of face data | AMBER | Photos deleted at once, signature only for verified, erased on deletion | Explicit consent screen before the camera: add |
| Contract unenforceable | AMBER | Section 3: versioned, hashed, stored, append-only, re-sign on change | Stamp duty; BSA section 63 certificate; consumer-law limits on clauses |
| Chargebacks and disputes | AMBER | Webhooks; payout paused while open; signed waiver and check-in as evidence | Clawback of paid-out money is manual |
| Recording or photographing guests | AMBER | Waiver clause and photo choice; host agreement bars recording | Host cannot yet see the photo choice; add to guest list; CCTV disclosure |
| Defamation in reviews and messages | AMBER | Intermediary status; reports; takedown | The 36-hour clock and queue are not built |
| Host misuses guests' details | AMBER | Host agreement clause; address only after booking; messages inside the app | Cannot detect copying |
| Society or landlord objection | AMBER | Declaration of permission | Unverified |
| Music licensing claim | GREEN-AMBER | Safety policy tells hosts | PPL/IPRS quote; likely public performance |
| Marketing "verified" overpromises | AMBER | The terms say what verification shows and does not show | Keep app copy aligned |

## 13. What no software can remove

A host who lies. A guest who drinks too much and drives. A fire in a flat with 30 people. A neighbour who calls the police. A regulator who decides we are the organiser. A judge who ignores a waiver. A data leak through a person. What we can do is reduce the chance, keep honest records of what everyone was told and agreed to, respond fast and well, insure the rest, and not promise safety we cannot deliver. Every sentence in the app that says "verified" or "safe" is a legal statement: have the lawyer read the app copy, not just these documents.

## 14. Incident playbook: the first hour

**Roles (assign names and phone numbers before launch).** Incident lead (a founder): decides. Safety contact: talks to the people involved. Records keeper: writes the timeline and preserves evidence. Legal adviser and insurer on speed dial. Nobody speaks to the press or posts publicly except the lead.

**Tools we have:** Admin Reports (an open report already holds the party's payout), Users (suspend), Listings (take down and refund everyone), Bookings, Agreements (what each person signed), Audit log, the host's guest list and check-in record, messages.

**An accident (injury, ambulance).**
1. Minute 0 to 5: is help on the way? Tell the host or guest to call 108 or 112; never delay for us.
2. Minute 5 to 15: open the party in Admin; mark the report; the payout is paused automatically.
3. Minute 15 to 30: contact the host and the injured guest separately; be kind; **no admission of fault, no promises of money.** Write down what each says.
4. Minute 30 to 60: preserve evidence (booking, check-in times, the signed waiver and declaration from Agreements, messages, the listing as it was). Notify the insurer. Decide whether to suspend the host pending review.
5. After: follow up with the guest; the legal adviser decides about any claim.

**An assault or harassment allegation.**
1. Safety first: if anyone is in danger, tell them to call 112 or 181; the police, not us, investigate.
2. Do not interrogate the person who reported; take a short factual note once; be trauma-aware; do not ask them to prove it to us.
3. Suspend the accused account (guest or host) and pause any payout while it is looked at; preserve messages, bookings, check-in data, agreements.
4. Offer to help the person report to the police and tell them about their rights; do not discourage a report.
5. Co-operate with the police on a written request (below). If the person reported is under 18, or the offence involves a child, report to the police: it is mandatory.
6. Inform insurer and legal adviser the same day.

**A police or government request.**
1. Route every request to the grievance officer and the legal adviser; nobody else hands over data.
2. Check it is in writing, signed by an officer of the right rank, cites the law, names the person and the data wanted. In a genuine emergency (imminent harm to life) give the minimum needed and get the paperwork after.
3. Give only what is asked; log the request, who approved it and what was sent (use a note in the audit log); respond within the 72 hours the IT Rules ask for.
4. A takedown order: act within 36 hours; record the order.

**A data breach.**
1. Contain: rotate the signing secret (all sessions end), the database and storage keys, the Razorpay and email keys if exposed; revoke tokens; stop the leak; snapshot the logs.
2. Assess: what data, how many people, since when.
3. **Report the cyber incident to CERT-In within 6 hours** of noticing (CERT-In directions of April 2022); keep logs for 180 days.
4. **Tell the Data Protection Board and every affected person** without delay, with the detailed report to the Board within 72 hours, as the DPDP Rules require (lawyer to confirm the exact timing). Tell Razorpay if payment data or keys are involved.
5. Tell the insurer immediately (late notice can void cover). Prepare a plain message to users: what happened, what data, what we did, what they should do.

## 15. What is built and what is not (for this workstream)

**Built:** versioned documents rendered by the server; hash and text stored with each signature; append-only consent records with idempotent keys; signing at sign-up (`terms`), per host (`host_agreement`, with `host_accounts.agreement_at` kept in step), per listing (`host_party_declaration`, required to submit) and per party for guests (`guest_party_waiver`, required to book, to pay and to join a waitlist); a global signing sheet in the app (the API answers 409 `consent_required` and the sheet opens, then the original action repeats); My agreements with a printable page; an admin Agreements lookup, audited; stronger drafts of eight legal pages.

**Not built (your list):** BYOB age by state or raised to 25; licence upload for "served"; per-state alcohol rules; TCS and PAN collection; the 36-hour takedown clock, annual rules reminder and 180-day retention; automatic data purge; a face-data consent screen; showing guests' photo choices to the host; CCTV disclosure line; FSSAI line for hosts who sell food; an evidence pack with the BSA section 63 certificate; a consent-withdrawal screen; Hindi versions of the legal text (the app has Hindi for other screens; consent is English only, which is a weakness for enforceability: ask the lawyer whether to offer Hindi and other languages).
