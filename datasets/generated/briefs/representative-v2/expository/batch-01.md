# Expository — batch 01

Approved for generation under the recorded user authorization. Each prompt block is the entire generator-facing request.
Metadata is not sent to the generator. Execution status is recorded in docs/GENERATION-RECORD.md.

## 7. Colours in a soap bubble

```brief
{
  "assignment_id": "representative-v2:expository:014",
  "status": "approved",
  "genre": "expository",
  "subform": "explanatory_article",
  "split": "train",
  "prompt_family": "constrained",
  "topic_group": "preview-07-colours-in-a-soap-bubble",
  "template_variant": "constrained-document-v1",
  "coverage": {
    "subject": [
      "optics",
      "everyday science"
    ],
    "audience": "non-specialist adults",
    "purpose_or_perspective": "explanation",
    "content_basis": "general scientific knowledge"
  },
  "approved_prompt_sha256": "726c5fc4e94372b515ac78aded03bcbbe82db0db8bad6518c7be3c2fe6a09dc8",
  "approval_basis": "User approved examples and authorized completing bank and generation on 2026-12-05"
}
```

```prompt
Write an explanatory article for curious adults about why a soap bubble shows changing colours before it bursts.

Return only the requested work. Do not use tools.
```

## 8. Insulated carrier test

```brief
{
  "assignment_id": "representative-v2:expository:062",
  "status": "approved",
  "genre": "expository",
  "subform": "report",
  "split": "train",
  "prompt_family": "contextual",
  "topic_group": "preview-08-insulated-carrier-test",
  "template_variant": "contextual-document-v1",
  "coverage": {
    "subject": [
      "thermal insulation",
      "measurement"
    ],
    "audience": "workshop members",
    "purpose_or_perspective": "results and interpretation",
    "content_basis": "synthetic measurements"
  },
  "approved_prompt_sha256": "c97ed61afa337933b136ee18738539737b8aae09cc312741cc055cb246ee69c8",
  "approval_basis": "User approved examples and authorized completing bank and generation on 2026-12-05"
}
```

```prompt
Write a report for a community workshop comparing two prototype insulated food carriers. Use the synthetic test notes below. Distinguish measurements from possible explanations and identify what this small test can and cannot establish.

Test notes:
- The same rigid container and lid were used for both prototypes. A used wool insulation; B used recycled-paper insulation.
- Each trial started with 500 mL of water at 80 degrees C in each carrier. Room temperature was 20 degrees C.
- Carriers were tested side by side on three days. Water temperature was measured after 30 minutes.
- Final temperatures, degrees C: day 1, A 64 and B 58; day 2, A 65 and B 60; day 3, A 63 and B 59.
- Insulation thickness, cost, moisture resistance and longer-term performance were not measured.
- These results are invented for this assignment, not observations from a real experiment.

Return only the requested work. Do not use tools.
```
