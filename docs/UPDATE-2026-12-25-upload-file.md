# 0.3.84 · GitHub builds the Claude plugin upload file after each passing check

Claude Code plugin 0.3.84, built on 0.3.83. Guide: [Run Rumbo on a cloud computer](CLOUD.md#keep-the-installed-copy-current).

**Before:** a claude.ai account runs the copy of the plugin its owner uploaded as a zip, and that copy does not follow this repository. On 2026-12-24 the copy in Claude cloud sessions was 0.3.79 while main was 0.3.82, so three releases of fixes were missing there, and each upload meant building the zip by hand.

**After:** after each push to main, once the full check and the Python 3.9 check pass on that commit, the Verify Rumbo run builds the upload file and saves it as the artifact `rumbo-claude-plugin-<version>`, kept 90 days. `scripts/package_claude_plugin.py` builds it from the files git tracks under `rumbo/`, with the plugin folder's contents at the top of the zip, the layout of the installed 0.3.79 copy. Fixed times, sorted names and fixed modes give the same bytes for the same commit, and the script prints the zip's SHA-256. Uploading it stays with the account owner. With 0.3.83's keep, a cloud session whose installed copy is older than the one that saved a kept record is told so at the start.

**Measured:** two builds of one commit are byte for byte the same (SHA-256 equal); the zip holds 240 files, 2.66 MB unpacked, the same file set as the files git tracks under `rumbo/`; the hooks in it run from the unpacked zip with exit 0 and no output where there is no record.

Tests: `tests/test_package_claude_plugin.py` (same bytes twice, the plugin at the top with executable hook scripts, its hooks running from the unpacked zip, the file set equal to what git tracks, the command's output).
