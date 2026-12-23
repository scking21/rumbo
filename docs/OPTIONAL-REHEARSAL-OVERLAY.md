# Optional local Rumbo skill overlay

Two read-only skills help compare a receiving worker’s account of a job and plan which prior checks may be affected by an artifact change. Neither skill establishes authority, acceptance, receipt provenance or runtime success.

The single canonical payload lives in `scripts/rehearsal-overlay/`. The normal local Codex archive, Claude marketplace source, hosted/Sites bundles, manifests and hooks do not select it. To build an **optional local QA archive** from reviewed source:

    python3 scripts/package_rehearsal_overlay.py --output /path/to/qa/overlay.zip

For an already staged local adapter, add `--check-target /path/to/staged/rumbo`, once per staging root. This checks the manifest shape and refuses destination collisions, including an exact duplicate, a changed existing file, a case-equivalent destination or a symlink. It compares destination component names using Unicode NFC plus case folding, including canonical alternatives such as a Kelvin sign for K. This is a conservative portability check, not a test on every filesystem. Unrelated paths and unrelated names are left alone. It also refuses a symbolic alias as the output file. Preflight does not change the target, prove who controls it or protect it from changing later. Keep the output outside the sources and staging targets.

This ZIP is an overlay, not a standalone plugin. Its only members are `rumbo/skills/rehearse-reader-handoff/SKILL.md`, `rumbo/skills/review-change-impact/SKILL.md` and `rumbo/scripts/rehearse.py`. The CLI examples in these skills use paths relative to the selected local plugin’s root (not the user's project). Supply a reviewed root explicitly; do not search arbitrary directories or guess an installed path.

The packaging command never overlays an installation, registers skills with a service or runs hooks. A successful comparison in an isolated staged copy is not evidence of actual provider discovery or model compliance.

## Optional check selector

Add `--with-test-selector` only to request a five-file overlay. This adds one independent skill, `select-discriminating-check`, and `scripts/select_check.py`; the three default overlay members are unchanged. Use it for bounded product QA when competing explanations can be compared via already permitted observations. It compares substantive, separately pinned observation rows with the declared options. It may return a conditional option for review, or hold and show distinct tradeoffs, never a trusted recommendation, operation, grant, diagnosis or instruction to run. Without the flag the original three-file overlay is byte-identical. Default adapter packages do not include either overlay.

## Complete Codex plugin with all three optional skills

For an explicitly opted-in local installation, build a complete plugin from the same reviewed source:

    python3 -I -S -B scripts/package_local_rehearsals.py --output /path/to/dist/rumbo-local-rehearsals.zip

This is a standalone local Codex plugin with the normal Rumbo identity, MCP configuration and existing skills. A distinct version suffix identifies its five added files. It does not add hooks, execute a skill, register a marketplace, change a project, or contact a provider. The stock local, Claude and hosted/Sites packages do not opt in. Install the selected complete artifact through the existing trusted Codex marketplace source, not by editing a cache or installing the overlay as a plugin. Verify the Codex version, installed skill list, and unchanged data/registration explicitly. Preserve the previous reviewed marketplace payload and installation receipt for rollback. Never replace an existing customized runtime with the stock payload until its previous behavior is verified on the replacement.
