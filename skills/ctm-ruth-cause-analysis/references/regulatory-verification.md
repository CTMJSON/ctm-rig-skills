# Regulatory verification check (before any CTM impact assessment)

Use this for **any** regulatory question — FCC rulemakings, dockets, orders, state laws, court decisions — before the answer says what the rule requires or how CTM is affected.

**Core principle:** a proposal is not a rule, a docket is not a decision, and a product feature is not a regulatory role. Verify the document and its status, compare the proposal with the rule in force, map the duty to the provider who would have to act, then challenge every CTM claim. An unsupported "CTM will have to…" is a failure even when the proceeding is identified correctly.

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

## Output contract

Lead with the **verified status** and **what, if anything, CTM needs to do now**. Then, for each material provision, use a four-part block: current rule → proposed change → who it applies to → what it could mean for CTM. Cite the source next to the claim. When a conclusion depends on CTM's role, state the missing fact and how the answer changes depending on it.

Suggested shape:

```
**Status:** [draft / adopted / published / effective] — [document ID], [docket], released [date] ([verified date]).
**CTM action now:** [none / monitor / X]. [One sentence.]
**For each provision:**
- **Current rule:** … (§/¶)
- **Proposed change:** … (¶)
- **Who it applies to:** … (provider role; condition)
- **CTM implication (analysis | conditional):** … [source]
**Unverified / would change the answer:** [fact 1, fact 2]
```

If there is a material comment deadline or compliance date, state it with its source and whether it is proposed or final. If the document is a draft and no deadline is set, say so.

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
