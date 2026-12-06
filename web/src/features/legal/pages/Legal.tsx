import { Link } from "react-router-dom";

type Page = { title: string; body: { h: string; p: string }[] };

/** Must equal the `terms` version in api/app/services/legal_docs.py (a test checks). Bump both when the words change. */
export const LEGAL_VERSION = "2026-12-06.1";

const COMPANY = "[Company legal name: to be filled in before launch]";
const ADDRESS = "[Registered office address: to be filled in before launch]";
const CITY = "[City for courts and arbitration: to be chosen with a lawyer]";

// TEMPLATES, not legal advice: a lawyer must review and complete these before real users sign up.
// Square brackets mark what the owner must fill in. See docs/LEGAL.md.
export const PAGES: Record<string, Page> = {
  terms: {
    title: "Terms of service",
    body: [
      { h: "Who we are", p: `Project Party is run by ${COMPANY}, ${ADDRESS} ("we", "us", "the Platform"). The Platform is an online marketplace where independent hosts list small private parties and verified guests book seats. We are an intermediary under the Information Technology Act, 2000. We do not organise, supervise, attend, insure or inspect any party or venue, and we are not a party to the arrangement between a host and a guest.` },
      { h: "Who can use it", p: "You must be 18 or older and legally able to make a contract. For a party with alcohol you must also meet the age limit shown on that party, which is never lower than the legal drinking age where the party is held. One person, one account. You must give true details. We may ask you to prove who you are and how old you are." },
      { h: "Verification", p: "To book or host you pass a live face check against your profile photo, confirm your phone number and confirm your email. This shows that a real person is behind the account. It does not prove the person is trustworthy, and it does not prove age: your date of birth is what you declared, and a host may check a government photo ID at the door." },
      { h: "Hosts and guests are on their own", p: "A party is the host's event in the host's place. The host is responsible for the venue, the licences, permissions and safety. A guest is responsible for their own conduct, belongings and safety. We try to reduce risk with verification, reviews, reports and refunds, but we cannot guarantee that a party will happen, will be safe, or will match its description." },
      { h: "Rules you accept", p: "You will follow the Community Guidelines, the Alcohol Policy and the Safety Policy. You will not post anything unlawful, false, hateful, harassing, obscene or that infringes someone's rights, and you will not use the Platform to hold an unlawful event, to sell drugs or illegal alcohol, to collect personal data for other purposes, or to take payment away from the Platform." },
      { h: "Payments, fees and tax", p: "Prices are in rupees. Guests pay the ticket price plus a platform fee shown before payment. Hosts pay a commission out of their ticket money. Taxes (such as GST) are added or included where the law requires, and we may deduct or collect tax at source where the law requires. Guests pay through Razorpay Software Private Limited (Razorpay), our payment processor, and Razorpay's own terms and privacy policy also apply to your payment. A failed or disputed payment, or a chargeback raised with your bank, is handled under Razorpay's and your bank's rules and ours; while a chargeback is open the host's payout for that party is held. We pay the host after the party as the Host Agreement says. The Refund Policy decides refunds." },
      { h: "Content you post", p: "You keep ownership of your photos and text. You give us a free, non-exclusive licence to show them on the Platform and in our promotion of your party for as long as the content is on the Platform. You promise you have the right to post it, and that people shown in it agreed." },
      { h: "Our role in complaints and takedowns", p: "If you think content or a listing breaks the law or these terms, use the report button or write to the Grievance Officer. We act on a lawful order or a complaint within the time the law gives us (36 hours for a government or court order; unlawful content that we are told of is removed or disabled within the time the Intermediary Guidelines require). We may remove content, cancel bookings, suspend or end an account where these terms or the law are broken, and we may give information to the police or a court where the law requires." },
      { h: "Limits on our responsibility", p: `To the extent the law allows, we are not liable for what happens at a party, for what hosts or guests do or say, or for indirect or consequential loss, and our total liability to you for anything arising from the Platform is limited to the amount you paid on the booking in question (or, for hosts, the commission we earned on the party in question). Nothing here limits liability that the law does not allow to be limited, and nothing takes away your rights as a consumer.` },
      { h: "Ending an account", p: "You can delete your account from your profile page once open bookings, parties and payouts are done. We can suspend or end an account that breaks these terms, the Community Guidelines or the law. Records we must keep for payments, safety and legal claims stay after deletion." },
      { h: "Changes", p: "If we change these terms in a way that matters, we will ask you to read and accept the new version before you next book or host. Each version and your acceptance of it is kept." },
      { h: "Law, courts and arbitration", p: `Indian law applies. Please write to the Grievance Officer first. A dispute we cannot settle is referred to arbitration by a sole arbitrator under the Arbitration and Conciliation Act, 1996, seated at ${CITY}, in English; or, for a consumer, may be taken to a consumer commission that has jurisdiction. Subject to that, the courts at ${CITY} have exclusive jurisdiction. This clause does not stop you approaching a consumer forum or any authority the law lets you approach.` },
    ],
  },
  privacy: {
    title: "Privacy policy",
    body: [
      { h: "Who is responsible", p: `${COMPANY} is the data fiduciary for the personal data on Project Party under the Digital Personal Data Protection Act, 2023 (DPDP Act). Contact: the Grievance Officer on the Grievance page.` },
      { h: "What we collect and why", p: "Account: name, email, phone, date of birth, password (stored scrambled), profile photo, bio, city, interests: to run your account, check you are 18 or older and let people know who is coming. Verification: three live photos taken during the face check, and a numeric face signature: to show a real person is behind the account and to stop one person opening many accounts. Bookings and payments: tickets, amounts, refunds, receipts, and for hosts a payout account (UPI id): to run bookings and pay hosts. Messages and reports: messages between you and a host or us, and reports: to help you and keep people safe. Agreements: each consent or waiver you sign, with the text, your typed name, time, device and network address: as proof, if there is ever a dispute. Technical: device, app and error information: to keep the Platform working and secure. We collect only what each purpose needs and use it for nothing else without asking you." },
      { h: "Your consent", p: "We process your data on your consent, which you give by creating an account and by the specific choices you make (for example allowing push alerts or photos of you at a party), and where the law allows without consent, for example to meet a legal duty, respond to a court or the police, prevent fraud or protect someone's life or safety. You can withdraw a consent any time from your profile or by writing to us. Withdrawing does not undo what we did before, and some features then stop working." },
      { h: "Face data", p: "A face is among the most sensitive data we hold, so we treat it that way. The live photos are checked in memory and deleted. Only a numeric face signature of a verified person stays, to stop duplicate accounts. If a check is doubtful a selfie goes to our review team, who can see it, and it is deleted as soon as they decide. The face signature is erased when you delete your account or if you are rejected. We never sell it or use it to identify you anywhere else. We do not collect your ID number. A host may ask to see a government ID at the door: they may look but must not copy or photograph it." },
      { h: "Who else sees your data", p: "Other people see your first name, photo, age range and interests. They never see your phone, email, surname or date of birth. A party's exact address is shown only to the host and to guests with a confirmed booking. A host sees the name and photo of guests who booked. We share data with: Razorpay Software Private Limited, our payment processor (your name, email, phone number, the amount and the booking reference, to take your payment, refund it and pay hosts; Razorpay is responsible for card and UPI details, which we never see or store), our email, SMS and push providers (to send messages), our hosting provider [name and country to be filled in], and the police, a court or a regulator where the law requires. These providers act on our instructions. We never sell your data." },
      { h: "How long we keep it", p: "Profile and account data: while your account is open, and erased within 30 days of deletion, except what we must keep. Payment, refund, payout and tax records: 8 years, as tax and company law require. Signed agreements, reports and safety records: 3 years after the party or after the account is closed, whichever is later, and longer if a claim is open. Live face photos: deleted at once. Face signature: until you delete your account. Messages: 12 months after the party. Server logs: 90 days." },
      { h: "Your rights", p: "You can ask to see the data we hold, get a copy, correct it, complete it, erase it, withdraw consent, and name someone to exercise these rights for you if you die or cannot act. Download your data and delete your account from your profile page, or write to the Grievance Officer. We answer within 30 days. If we do not solve your complaint you may complain to the Data Protection Board of India." },
      { h: "Children", p: "Project Party is for people aged 18 and over. We do not knowingly collect data from anyone under 18. If we learn that an account belongs to someone under 18, we close it and erase its data." },
      { h: "Security and breaches", p: "Passwords are stored scrambled, traffic is encrypted, private files are kept apart from public ones and staff access to sensitive items is logged. If a breach of personal data happens, we will tell the Data Protection Board and the people affected, as the law requires." },
      { h: "Questions or complaints", p: "Write to the Grievance Officer using the details on the Grievance page. We acknowledge within 24 hours and answer within 15 days." },
    ],
  },
  grievance: {
    title: "Grievance officer",
    body: [
      { h: "Who to write to", p: `Grievance Officer: [name to be filled in before launch]. Email: [grievance email to be filled in before launch]. Postal address: ${ADDRESS}. Hours: [days and hours to be filled in].` },
      { h: "What you can write about", p: "Anything about how we handle your personal data; a listing, message or person on Project Party that you believe breaks the law or our rules; a payment, refund or booking problem; or a decision about your account." },
      { h: "What happens next", p: "We acknowledge your message within 24 hours and give you an answer within 15 days. A complaint about content that is unlawful, or that shows a person without consent in a private or intimate way, is acted on within 24 hours of the complaint. For a booking or payment problem the fastest way is Help, then Write to us, from the booking itself." },
      { h: "Seller details for consumers", p: `Seller: ${COMPANY}. Registered office: ${ADDRESS}. GSTIN: [to be filled in once registered]. Customer care: the email above.` },
    ],
  },
  "host-agreement": {
    title: "Host agreement",
    body: [
      { h: "You host as yourself", p: "You are an independent host, not our employee, partner or agent. You choose whether to host, what to charge and whom to approve, within these rules and the law." },
      { h: "Your venue and the law", p: "You confirm you may use the venue for a gathering of this size and kind: you own it, or the owner, landlord or housing society allows it. You will follow every law that applies: alcohol licences and permits, food licensing, noise limits, police permission where needed, fire and building safety, and music licensing. You will not list or hold an unlawful event." },
      { h: "Honest listing", p: "Your photos, address, description, capacity, age limit, alcohol policy and cancellation policy must be true. Once guests have booked, the details they agreed to are locked." },
      { h: "Your guests and their data", p: "You will look after your guests and keep to the house rules you published. You may use guests' details only to run the party they booked. You will not share, post or keep them, record or photograph guests without permission, or copy or photograph an ID you are shown." },
      { h: "Getting paid", p: "Guests pay us. After your party we pay you the ticket money less our commission and any tax we must deduct or collect (tax deducted at source under section 194-O of the Income-tax Act, and tax collected at source under the GST law). Payouts are made to your UPI id after a delay (three days while you are a new host, one day after you have earned trust). A payout needs at least one guest checked in at the door. An open report or a chargeback holds the money until it is decided." },
      { h: "Your taxes", p: "You are responsible for your own taxes on what you earn, including GST if you must register. Our statements are a record, not tax advice." },
      { h: "Cancelling", p: "If you cancel, every guest is refunded in full and you receive a strike. Three strikes end your ability to host." },
      { h: "Safety and incidents", p: "Keep to your declared capacity and keep exits clear. Ask anyone to leave who is unsafe, underage or unwelcome. Call the police (112) or an ambulance (108) whenever needed. Tell us about any accident, assault allegation or police visit at your party on the same day." },
      { h: "Responsibility and indemnity", p: "You are responsible for your party, your venue and your property. To the extent the law allows you will compensate us and your guests for loss, injury, damage, fines and legal costs caused by your breach of law, your false statements or your negligence, including claims by third parties." },
      { h: "Changing your payout account", p: "After you change your UPI id, payouts pause for 7 days to protect you if your account is taken over." },
      { h: "Signed for each party", p: "Before each listing goes for review you will sign a host declaration for that party (venue permission, capacity and fire safety, alcohol and licence, noise and police, nothing unlawful, accurate listing, your responsibility and indemnity). Each signed copy is kept and you can read it under My agreements." },
    ],
  },
  community: {
    title: "Community guidelines",
    body: [
      { h: "Be kind", p: "No harassment, hate, threats or unwanted advances. Respect people's boundaries, consent and the host's rules. Touching someone without consent, or any sexual behaviour at a party that someone does not want, is grounds for removal and a report to the police." },
      { h: "Be honest", p: "Use real photos and real details. Do not pretend to be someone else, run a fake listing, or take money outside the Platform." },
      { h: "Stay safe", p: "Look after yourself and your friends. Never drive or ride after drinking. Use the report button if something feels wrong: reports during a party are looked at first. In an emergency call 112 first, then tell us." },
      { h: "Respect privacy", p: "Do not film, record or photograph other guests, or the inside of someone's home, without their permission. Do not share anyone's name, number or address." },
      { h: "No drugs, weapons or unlawful acts", p: "Illegal drugs, weapons, gambling for money, and any act that breaks the law are banned at every party." },
      { h: "What happens if you break the rules", p: "We may warn you, cancel a booking, remove a listing, hold a payout, suspend your account or end it, and report to the police where the law requires. You can appeal through the Grievance Officer." },
      { h: "Keep it on the app", p: "Pay and chat through Project Party so we can protect you." },
    ],
  },
  alcohol: {
    title: "Alcohol policy",
    body: [
      { h: "The law decides", p: "Alcohol is regulated by each state. The legal drinking age is 21 in some states and 25 in others (for example 25 for liquor in Delhi and Punjab), and some states are dry. Selling or serving alcohol without a licence or permit is an offence. Project Party does not license, sell or serve alcohol and does not check any host's licence." },
      { h: "The four choices a host has", p: "No alcohol: none may be brought or served. Bring your own: guests bring their own for themselves; the host sells and serves none and charges nothing for it. Served: the host serves alcohol and declares they hold the licence or permit the state requires. Licensed venue: the party is at a venue that holds its own licence." },
      { h: "Age limits we enforce", p: "A party with no alcohol is 18 and over. Bring your own is 21 and over. Served and licensed venue are 25 and over. A host may set a higher limit, and a guest must also meet the legal drinking age where the party is held. The host checks ID at the door." },
      { h: "What hosts must never do", p: "Sell alcohol, take payment for it, or include it in a ticket price unless they hold the licence. Serve a person who is under age or visibly drunk. Pass alcohol to anyone under age." },
      { h: "What guests must never do", p: "Drive or ride after drinking, bring alcohol to a no-alcohol party, give alcohol to anyone under age, or pressure anyone to drink." },
      { h: "If we find a breach", p: "We remove the listing, may cancel the party and refund guests, and may suspend the host. We may give information to the authorities." },
    ],
  },
  safety: {
    title: "Safety policy",
    body: [
      { h: "What we do", p: "We verify every guest and host, show the exact address only after booking, let guests and hosts report a problem from the booking, look at reports during a party first, hold a host's payout while a report is open, and keep a record of what each person agreed to." },
      { h: "What we do not do", p: "We do not visit, inspect, supervise or insure any venue or party. A listing's capacity, fire safety, licences and rules are the host's statements, which the host signs." },
      { h: "Hosts: capacity and fire", p: "Keep to your declared capacity. Keep stairs and doors clear and know where the exit, the fire extinguisher and a first-aid kit are. No open flame or hazard that is unsafe for guests." },
      { h: "Hosts: noise and neighbours", p: "Outdoor loudspeakers and loud music are restricted at night (generally 10 PM to 6 AM) and in many places need permission. Tell your neighbours and stop when asked. A police or society complaint can end your party." },
      { h: "Hosts: music", p: "Playing recorded music to a public audience can need a licence from the music rights bodies (PPL and IPRS). A small private gathering is generally not public. If you charge entry for a large event, check." },
      { h: "Guests: look after yourself", p: "Tell a friend where you are. Keep your belongings with you. Arrange your way home before you drink. Leave if you feel unsafe and report it." },
      { h: "In an emergency", p: "Police 112, ambulance 108, women's helpline 181. Then tell us from the booking or at the Grievance page, the same day. We will help with records and, where the law requires, with the police." },
    ],
  },
  refunds: {
    title: "Refund policy",
    body: [
      { h: "If you cancel", p: "You get back a share of your ticket price, set by the party's cancellation policy and how far ahead of the start you cancel. The platform fee is never refunded when you cancel. The policy and the exact shares are shown on the party page and in the consent you sign before booking." },
      { h: "Flexible", p: "100% of the ticket from 24 hours or more before the start; 50% in the last 24 hours; nothing after the start." },
      { h: "Moderate", p: "100% of the ticket 72 hours or more before the start; 50% from 72 to 24 hours before; nothing in the last 24 hours or after the start." },
      { h: "Strict", p: "50% of the ticket 72 hours or more before the start; nothing after that." },
      { h: "If the host cancels or we cancel the party", p: "You get everything back, including the platform fee, automatically." },
      { h: "If you are refused entry", p: "If you cannot show a valid government ID, are under the party's age limit, are visibly intoxicated, or break the house rules, the host may refuse entry or ask you to leave. Your ticket is then treated as used and is not refunded. If the host refuses you for no good reason, write to us and we will look at it." },
      { h: "If you give your ticket away", p: "A ticket can be transferred once. After a transfer the new owner cannot cancel for a refund." },
      { h: "If a payment arrives too late", p: "If your seats were released before your payment arrived, you are refunded in full." },
      { h: "How a refund is paid", p: "To the payment method you paid with, through Razorpay. We start it at once, but a card refund can take 5 to 7 business days to reach your bank, and a UPI refund is usually faster. A refund is never paid in cash. Wallet credit has no cash value." },
      { h: "Disputes", p: "If you think a refund is wrong, write to the Grievance Officer. Your right to approach a consumer forum is not affected." },
    ],
  },
};

export function Legal({ slug }: { slug: string }) {
  const page = PAGES[slug];
  return (
    <article className="space-y-5 py-4">
      <h1 className="text-3xl">{page.title}</h1>
      <p className="text-sm text-muted">Version {LEGAL_VERSION}</p>
      <p role="note" className="rounded-xl border border-warning p-3 text-sm text-warning">This is a template, not legal advice. It will be reviewed by a lawyer before launch. Text in [square brackets] is still to be filled in.</p>
      {page.body.map((s) => (
        <section key={s.h} className="space-y-1">
          <h2 className="text-xl">{s.h}</h2>
          <p>{s.p}</p>
        </section>
      ))}
      <nav className="flex flex-wrap gap-x-4 border-t border-border pt-2 text-sm text-muted" aria-label="Legal pages">
        {Object.entries(PAGES).map(([key, p]) => <Link key={key} to={`/${key}`} className="inline-block min-h-11 py-3 underline">{p.title}</Link>)}
      </nav>
    </article>
  );
}
