---
name: laws
description: Use when writing or qualifying a finite Bend tool law.
---

1. Confirm the exact tool and enum field with the operator. Give the law a stable ID and make sure no existing guard already owns that rule.
2. Start from `examples/tool-mode/law.json`. List all declared values in `rows`, set `unknown` to `false`, and write the `allow` list as the decision. Keep the expected row verdicts independent. Write a short static alternative for refused calls.
3. Run `hermes bend qualify-law SPEC --output NEW_PACK`. Require a passing receipt listing every named row plus unknown. Flip one expected verdict in a copy of the spec and confirm that qualification refuses it; do not deploy the copy.
4. Give the pack digest, exact scope and evidence to the operator. Start in `shadow`. Verify benign allow, deny and unknown calls before the operator pins the pack in `enforce` mode. Restart after changing the profile. Never infer a grant from a proof receipt.
