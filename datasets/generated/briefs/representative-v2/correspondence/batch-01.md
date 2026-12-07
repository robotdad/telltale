# Correspondence — batch 01

Approved for generation under the recorded user authorization. Each prompt block is the entire generator-facing request.
Metadata is not sent to the generator. Execution status is recorded in docs/GENERATION-RECORD.md.

## 11. The shared house

```brief
{
  "assignment_id": "representative-v2:correspondence:003",
  "status": "approved",
  "genre": "correspondence",
  "subform": "personal_letter",
  "split": "train",
  "prompt_family": "contextual",
  "topic_group": "preview-11-the-shared-house",
  "template_variant": "contextual-document-v1",
  "coverage": {
    "subject": [
      "shared housing",
      "friendship"
    ],
    "audience": "a friend",
    "purpose_or_perspective": "personal news",
    "content_basis": "invented situation"
  },
  "approved_prompt_sha256": "4506d38ecd73c80e0d18db80b1bf1763660a500aa08330cfc6ec92dc29a85dae",
  "approval_basis": "User approved examples and authorized completing bank and generation on 2026-12-05"
}
```

```prompt
Write a personal letter to a friend about your first month sharing a house with two strangers. You like one housemate and find the other's habits difficult. You want to tell the truth without turning the letter into a complaint.

Return only the requested work. Do not use tools.
```

## 12. Duplicate invoice

```brief
{
  "assignment_id": "representative-v2:correspondence:016",
  "status": "approved",
  "genre": "correspondence",
  "subform": "professional_email",
  "split": "train",
  "prompt_family": "concise",
  "topic_group": "preview-12-duplicate-invoice",
  "template_variant": "concise-document-v1",
  "coverage": {
    "subject": [
      "purchasing",
      "billing"
    ],
    "audience": "supplier accounts contact",
    "purpose_or_perspective": "request for correction",
    "content_basis": "synthetic transaction"
  },
  "approved_prompt_sha256": "5d359ebaee56146592d9f22adb59655078dd14ff7ca852b9373c3221cac65991",
  "approval_basis": "User approved examples and authorized completing bank and generation on 2026-12-05"
}
```

```prompt
Write an email to a supplier asking them to correct invoice INV-2048. The invoice charges twice for the same delivery: 36 pounds on each line. The goods arrived correctly, and you want to resolve the billing error while keeping a good working relationship.

Return only the requested work. Do not use tools.
```
