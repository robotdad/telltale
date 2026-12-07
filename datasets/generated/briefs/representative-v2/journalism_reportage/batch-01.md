# Journalism Reportage — batch 01

Approved for generation under the recorded user authorization. Each prompt block is the entire generator-facing request.
Metadata is not sent to the generator. Execution status is recorded in docs/GENERATION-RECORD.md.

## 5. Compost collection trial

```brief
{
  "assignment_id": "representative-v2:journalism_reportage:003",
  "status": "approved",
  "genre": "journalism_reportage",
  "subform": "news_article",
  "split": "train",
  "prompt_family": "contextual",
  "topic_group": "preview-05-compost-collection-trial",
  "template_variant": "contextual-document-v1",
  "coverage": {
    "subject": [
      "municipal services",
      "environment"
    ],
    "audience": "local readers",
    "purpose_or_perspective": "reporter",
    "content_basis": "synthetic reporting notes"
  },
  "approved_prompt_sha256": "05355f55fb7ad659d4f60609b6b8faca72606ada2b93b552177d82d972ecd80e",
  "approval_basis": "User approved examples and authorized completing bank and generation on 2026-12-05"
}
```

```prompt
Write a local-news article using the reporting notes below. The town, people and quotations are invented for this assignment. Use the supplied facts and quotations without inventing additional reporting.

Reporting notes:
- Bellwick council voted to begin a household food-scrap collection trial on 3 March.
- The six-month trial covers 1,200 East Ward households. Participation is voluntary.
- Households receive a kitchen caddy and an outdoor bin, with weekly collections.
- The budget is 84,000 pounds from an existing waste-reduction grant.
- Before deciding whether to expand, the council will measure participation, contamination and weight diverted from general waste.
- Waste officer Nisha Patel: "We need to find out what works on an ordinary street, not just on paper."
- Resident Martin Cole supports the trial but wants clearer instructions for shared bins: "People in flats need to know who is responsible when something goes in the wrong bin."

Return only the requested work. Do not use tools.
```

## 6. The piano technician

```brief
{
  "assignment_id": "representative-v2:journalism_reportage:055",
  "status": "approved",
  "genre": "journalism_reportage",
  "subform": "profile_or_interview_feature",
  "split": "train",
  "prompt_family": "constrained",
  "topic_group": "preview-06-the-piano-technician",
  "template_variant": "constrained-document-v1",
  "coverage": {
    "subject": [
      "skilled maintenance",
      "music"
    ],
    "audience": "arts readers",
    "purpose_or_perspective": "observational profile",
    "content_basis": "synthetic interview notes"
  },
  "approved_prompt_sha256": "ad1fc1ba87aae50cce727563bb961bbd0e5ac7c7afffff973beb5c216da656cf",
  "approval_basis": "User approved examples and authorized completing bank and generation on 2026-12-05"
}
```

```prompt
Write a magazine profile of piano technician Lena Ortiz from these interview and observation notes. All people, events and quotations are invented for this assignment. Build the profile around her work; use only the supplied facts and quotations for reporting.

Notes:
- Ortiz, 46, has maintained the rehearsal pianos at Westhaven Civic Theatre for eleven years.
- She previously repaired cash registers and learned piano maintenance through an apprenticeship.
- The interview occurs before a youth orchestra rehearsal. A pianist reports a slow middle-register key. Ortiz removes the front panel, tests the action and finds loose felt.
- Her toolkit contains a tuning lever, wedges and spare parts. She keeps handwritten maintenance cards for each instrument.
- Ortiz: "Most days the instrument tells you what happened if you stop touching it for a moment."
- Ortiz: "I don't play well enough to give a concert. That doesn't stop me helping someone else give one."
- When rehearsal begins, she listens from the back of the room before leaving.

Return only the requested work. Do not use tools.
```
