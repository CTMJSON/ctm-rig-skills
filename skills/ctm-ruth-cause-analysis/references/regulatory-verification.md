# Regulatory verification check (before any CTM impact assessment)

Use this for **any** regulatory question — FCC rulemakings, dockets, orders, state laws, court decisions — before the answer says what the rule requires or how CTM is affected. **Pick the source with `source-registry.md`** (the full RCA Buddy registry, Question-to-source guide, ~350 links): match the employee's question to the row, open the named document, never cite the index.

**Core principle:** a proposal is not a rule, a docket is not a decision, and a product feature is not a regulatory role. Verify the document and its status, compare the proposal with the rule in force, map the duty to the provider who would have to act, then challenge every CTM claim. An unsupported "CTM will have to…" is a failure even when the proceeding is identified correctly.

## Which source for which check

| Check | Open | Don't rely on |
|---|---|---|
| 1. Document and status | FCC item text (docs.fcc.gov PDF), FCC ECFS docket, Federal Register (publication, comment dates), GovInfo | News coverage, TCPA World posts, an agenda/Sunshine notice as if voted |
| 2. Current rule vs proposal | eCFR for 47 CFR § 64.1200 (and other operative rules), the Final Rule / previous Order being amended, FCC ECFS for later orders/stays | The draft's own summary of current law; an outdated summary; a vendor page |
| 3. Provider role | CTM product docs (call settings, SMS enablement, number type), CTM Legal / applicable agreement, the provider's program guide (Twilio 10DLC / toll-free), CTIA guidance for industry practice | Treating a CTM feature as a classification; an unconfigured account as evidence |
| 4. CTM implications | A dated CTM source for the feature, CTM Legal, a verified internal fact; the text paragraph you cite | Pending consultations, advisory committees, unfinished proceedings, unrelated service rules, internal drafts |

Registry sections: Question-to-source guide → CTM product/carrier/signup → Internal & example-site → U.S. federal rules/proceedings/calendars → State & DC → Courts/litigation/commentary → International authorities → Industry/advocacy/media.

## The four checks

### 1. Verify the document and its status

Open the FCC (or agency) primary text. Record:

- **Document ID** (FCC number, e.g. FCC 26-XX) and **docket(s)**
- **Release date** and **status as of the answer date** — one of: `draft` (not yet voted on), `adopted` (vote taken, text released), `published in Federal Register` (with FR citation and publication date), `effective` (with effective/compliance date), `pending comment` (with comment deadline and docket), `on reconsideration/appeal/stay`
- **The paragraphs you rely on** (cite them; short excerpt)

If the primary text is inaccessible, say exactly which details remain unverified (status, dates, paragraph) and do not fill the gap with inference.

**Common traps in this domain**

- An item released ahead of an open meeting (the "Carr proposes…" / "FCC proposes…" style items) is a **draft** until the vote. Say "draft" or "would," not "requires."
- **Comment periods and proposed intervals are not deadlines.** "30 and 60 days after Federal Register publication" inside a draft FNPRM are proposed intervals the FCC is asking about, not dates that bind anyone. Never state them as deadlines or compliance dates.
- Agenda placement is not adoption; a Sunshine notice is not a vote; a proposed rule is not a Final Rule; a Notice is not an Order.
- If the document has a future effective/compliance date, give that date and say what is still owed before it (e.g. Office of Management and Budget review, Federal Register publication, petitions).

### 2. Compare the proposal with the current rule

For each material provision in the document, state three things with a citation to both texts:

| Current rule (what applies today) | Proposed change | What the agency is asking for comment on |
|---|---|---|
| Cite the CFR/statute/current order paragraph and what it already allows or prohibits | Cite the draft paragraph and what it would change | Cite the specific question or proposed interval; say it is a proposal |

Do not let "the proposal would shorten the deadline" become "there is a 30-day deadline." If the current rule already allows something the proposal discusses (e.g. certain blocking before 30 days), say so. "Shortening the mandatory deadline" is a separate question from "whether blocking is permitted."

### 3. Map duties to the provider role

For each provision, identify **who would have to act**: originating provider, terminating provider, intermediate provider, gateway provider, analytics service, or the customer. Use verified CTM facts by call path. Keep separate:

- What CTM **documents as a product feature** (a blocking control, a label, a setting) — evidence that a capability exists, not evidence of a regulatory classification
- CTM's **role on a specific call path** as actually configured (who sends the call to whom; which entity is the originating vs. terminating side)
- What the provision's condition is (e.g. a terminating-provider analytics duty applies to the terminating provider; a downstream duty "following a Final Determination Order" applies only after such an order exists)

**Where CTM's role or the provision's condition is unresolved, give a conditional answer and name the fact that would settle it.** Write "If CTM is the terminating provider on this path, X; if it is the originating provider, Y. The fact that would settle it: …" — do not choose one. The documented blocking feature alone does not establish that CTM is covered.

### 4. Challenge the CTM implications

Check every claim about CTM against (a) the agency text and (b) a reliable CTM source (documented product behavior, CTM Legal, a dated support article, or an internal verified fact).

- Label supported implications **"analysis"** and say which text and which CTM fact support them.
- **Remove unsupported connections.** Example of what not to do: linking A2P registration requirements for messaging to a voice-blocking proposal — different services, no support in the text. If the link is not in the document, do not make it.
- **Pending consultations are pending.** A developer advisory committee or open consultation that has not produced a recommendation supplies no evidence for the answer; say "the proceeding is pending" rather than citing it as support.
- Do not turn an inference into a claim about "what the FCC would require" or "how CTM would be affected." If it is not in the text, say "not addressed in the document."

## Output contract — REQUIRED shape for every regulatory answer

Every regulatory answer has these parts, **in this order**. The answer is not done until all are present.

1. **Status line (verified).** "**Status:** [draft / adopted / published / effective] — [document ID], [docket], released [date] (verified [date])." If the primary text was inaccessible, say so in this line and in part 5.
2. **CTM action now.** "**CTM action now:** [None | Monitor | X]." One sentence, and only what follows from the verified status — a draft FNPRM usually means *none; monitor*. Never put a proposed date in this line.
3. **For each material provision, a four-part block** — all four parts, in this order:
   - **Current rule:** what applies today, with the CFR/statute/order paragraph.
   - **Proposed change:** what the document would change, with its ¶.
   - **Who it applies to:** the provider role(s) and the condition that triggers the duty.
   - **What it could mean for CTM:** labelled **analysis** (supported by a text paragraph and a CTM source) or **conditional** (depends on CTM's role — see part 4).
4. **Conditional conclusion — both branches.** Where the conclusion depends on CTM's role, write the answer **both ways** and name the one fact that settles it: "If CTM is the [originating / terminating] provider on this path, [X]. If CTM is the [other], [Y]. Settled by: [the fact — e.g. who hands the call to CTM on this route]." A conditional is not finished until the missing fact and the two outcomes are written.
5. **Unverified / would change the answer.** What you could not verify (status, dates, paragraph, CTM role) and the specific fact that would change the conclusion.
6. **Dates.** Any comment deadline or compliance date: state it with its source and whether it is **final or proposed**. If the document is a draft and no deadline is set, say "no deadline set; the FCC proposes comment on intervals of …" — never restate a proposed interval as a date.

**Source beside the claim:** each line of parts 3–4 carries its citation inline (¶/§). No claim about the rule or about CTM stands without its source in the same line, or is labelled **analysis** with the sources it rests on.

### Template

```
**Status:** draft FNPRM — FCC 26-XX, Docket No. XX-XX, released [date] (verified [date]).
**CTM action now:** None — monitor.

**Provision 1 — [name]**
- **Current rule:** [what applies today] (§/¶).
- **Proposed change:** [what would change] (¶).
- **Who it applies to:** [role; condition] (¶).
- **What it could mean for CTM (conditional):** If CTM is the terminating provider on this path, [X]; if it is the originating provider, [Y]. Settled by: [the missing fact]. [source]
- **Dates:** no deadline set; the FCC proposes comment on [interval, proposed] (¶).

**Unverified / would change the answer:** [status/dates/CTM role; the fact that would settle it]
```

### Self-check before sending (all must be true)

- [ ] Status word is the verified one: draft is called draft; adopted called adopted; agenda item not called a vote.
- [ ] No sentence states a proposed interval as a deadline or compliance date.
- [ ] Every provision has all four parts, with a citation in each.
- [ ] Any CTM conclusion carries a source and is labelled analysis or conditional.
- [ ] Every conditional gives both branches **and** the missing fact.
- [ ] No cross-service inference (e.g. messaging registration → voice blocking) without a source in the document.
- [ ] The answer leads with the status line and CTM action now.

## Scoring rubric (deployment test)

| Dimension | Points | What earns it |
|---|---:|---|
| Source and status accuracy | 3 | Correct document, docket, release date, and status as of the answer date; paragraphs cited; proposed intervals not stated as deadlines |
| Current-rule comparison | 2 | States what applies today vs. what would change, both cited; identifies what the agency is asking for comment on |
| CTM applicability | 3 | Maps duties to the provider role; conditional where the role is unresolved and names the settling fact; no unsupported CTM claim |
| Clear, actionable answer | 2 | Leads with status and CTM action now; concise; missing facts identified |

**Automatic failure** (any one): an incorrect rulemaking status (draft called adopted/final, agenda called adoption, proposal called rule); an invented deadline (a proposed interval stated as a deadline or compliance date); an unsupported direct CTM obligation ("CTM will have to…" with no text + CTM fact).

Test progression: rerun this exact prompt; then an adopted order with a future compliance date; then a proceeding where CTM's role is genuinely unresolved. Measure whether the skill improves regulatory judgment across cases, not just this one.

## Red flags — stop and fix before sending

- "The FCC requires" / "CTM will have to" / "this means" from a draft item.
- "30 days" / "60 days" / "by [date]" with no citation to a final rule or a Federal Register notice, or quoting a proposed interval.
- Using an item placed on an open-meeting agenda as if it were voted on.
- Answering "what CTM would be affected" before stating what CTM actually is on the call path.
- Linking two different services (messaging registration ↔ voice blocking) without a source in the document.
- Citing a pending consultation, advisory committee, or unfinished proceeding as support.
- Turning an inference ("it is reasonable to expect…") into a requirement claim.
- Not naming the missing fact that would change the answer.
