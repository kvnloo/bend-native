# Catalog entry draft: Bend

**Repository:** `kvnloo/bend-native` (AGPL-3.0)

**Install:** `hermes plugins install kvnloo/bend-native --enable` (pin a reviewed revision with `--ref`).

**What it adds:** `bend_verify`, bounded pure `bend_run`, and opt-in finite tool-call laws. Qualification uses the installed Bend toolchain and Lean. Law enforcement is off by default; operators choose exact scope and pin each qualified artifact. The plugin does not sandbox general source or replace any Hermes approval guard.

**Reviewer verification:** use the demo in `examples/tool-mode`, check that the preview is blocked and calculation succeeds, then clear the law list and restart. Do not publish this draft upstream from the build task.
