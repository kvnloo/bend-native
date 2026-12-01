# Finite tool-call laws

`bend_verify` continues to check projects. It grants no execution authority. `bend_run` accepts only a bounded U32 expression tree. An operator chooses where a law applies; existing Hermes, shell, spending and publication guards keep their existing owners.

`hermes bend qualify-law` generates a total Bend decision over a finite enum domain plus an unknown class. The `allow` array implements the decision; `rows` independently claims its output. Qualification generates one named equality per row and one for unknown, invokes the existing BendTT verifier on the private snapshot, then runs the same finite function across every class and compares its outputs. The output binds each named row and the snapshot, runtime and kernel identities. A mismatch produces no pack. Arbitrary Bend programs are not accepted as a qualification input.

The profile pins both the expected SHA-256 and the exact tool scope before the pack is loaded. These are the authority; metadata inside a pack is not a signature. The hook freezes the bounded table at startup, projects one JSON field, and returns only a block or no directive. A broken pack blocks only its configured enforce scope; shadow does not veto. No compiler or model runs during dispatch. Change the pin/config and restart after reviewing a new pack.

The proof checks the emitted book, not the translator, the Python projection, the policy author's intent, or the final call after unrelated argument-rewriting plugins. This gate does not cover direct registry, unmediated execution, or downstream subprocesses. Prefer one enforcer and no later rewriting for the same argument scope.

Later: general Bend path/source execution requires a separate, approved permission-preserving sandbox. This plugin does not supply one.
