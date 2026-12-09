# Steam 1.1.2 / Build 27241327 validation

Checked: 2026-12-09T09:15:03.923380+09:00

The public Steam branch, installed manifest and patch target all identify build 27241327. Official Steam news announces 1.1.2. Steam completed this update during the initial check; the stable original PCK SHA256 is `3030ad627dec1a3832ce845c62e901cf9386bde675c6e2d460060c0c3e47a956`. The EXE is unchanged.

## Changes

- Rebased all locally recovered scripts on 1.1.2; 15 of the previous 48 patch targets had changed. No recovered game sources or encryption keys are distributed.
- Translation version 1.1.2.0: 2739 catalog entries, 2535 runtime messages and 204 guide fields. Added ranked entry requirements, terms, timers/activity, profile restoration labels, 37 titles and the high-five paragraph; retained the shifted etiquette paragraph.
- Rank names use a dedicated translation context. Presentation of `pro 3` becomes `プロ` and `ディビジョン3`; the original rank label parsing, IDs, VERSION 1.1.2, network PROTO 88, ranked terms version 2, matchmaking and physics are preserved.
- Refreshed the distributable deltas, source snapshot, release notes and source locations. Fixed the validation report to read the guide count from the manifest.

## Validation

- 54 unit tests; catalog placeholder validation and all payload/source snapshot checks passed.
- 60 windowed runtime checks passed, exit 0, zero script/runtime errors. Includes version/protocol, rank name context and division, participation formats, ranked terms, added title and guide, settings migration, Japanese Label3D callouts, and actual gift opening/history.
- 198 real menu layout combinations fit, including long labels, parties and matchmaking; tooltips passed and no runtime errors.
- All 51 patched resource hashes passed; all 14,183 untouched original resources match byte for byte, including matchmaking and physics changes.
- The exact standalone EXE passed install/reapply/restore, Steam-update backup migration, unsupported/tampered PCK and incompatible-key rejection on a disposable copy. No Python or uv on PATH; Japanese package path and different working directory exercised. Original restored byte for byte. Japanese font coverage: 1007 required codepoints, no omissions.
- Visually reviewed the actual menu, ranked card and agreement screenshots. Japanese labels and buttons fit and show no missing glyphs. Ranked values are local fixtures; no online match or ranked queue was entered.
- The full-menu screenshot fixture exits with three GLES3 texture/RenderingServer cleanup errors. The identical fixture on the unmodified game reproduces the exact same three messages. No script errors; the dedicated runtime and menu-layout probes complete without errors. These upstream shutdown messages are not reported as a clean full-menu log.

## Artifacts and scope

- Screenshots: `menu-1.1.2.png`, `ranked-1.1.2.png`, `ranked-terms-1.1.2.png`.
- Runtime/resource/layout/visual JSON evidence is named with build 27241327; `patch-validation.json` records exact standalone EXE checks.
- Patched PCK SHA256: `196b5ef39a1d9ad755e583ab5904476f8a8001cb5b16109515f4f5e74cfba0ec`.
- Local standalone EXE SHA256: `fb1882115fd6b4157ef357bfd4fe8f7f594a274b919267ae9eaf4e3ed3db506c`. CI produces its own separately frozen EXE.
- Actual Steam files and user saves were not modified by the patch work. Steam updated the installation itself. Validation used isolated game copies and save directories; validation games are closed.
