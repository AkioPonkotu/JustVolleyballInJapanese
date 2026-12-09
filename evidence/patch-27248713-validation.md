# Steam 1.1.4 / Build 27248713 validation

Checked: 2026-12-09T14:02:44.838087+09:00

Public and installed build 27248713 / depot 5560250652097681876 supersedes this morning's build 27241327. The official news API still lists 1.1.2; decompiled GameConfig.VERSION confirms 1.1.4. Original PCK SHA256: `50bd8232864cc53190decc67d3b8c2b5178f895aad7e7e184943183957cb8503`.

## Changes

Eight original scripts changed, with no added or removed resources. Six are patch targets: game_config, main, net, ranked, menu and player_menu. Recovered all eight locally and rebuilt six payloads against the updated sources. Unpatched migrate and quick_play are retained byte for byte. This preserves upstream reconnection, migration, ranked result persistence/retry, token refresh, party search and controller input fixes. Translation version is 1.1.4.0, protocol remains 88. Catalog and guide are unchanged; newly added literals are internal keys/logs/version, with no new display messages requiring translation. No recovered game source or keys are distributed.

## Validation

- 54 unit tests and all payload/source snapshot checks passed.
- 60 windowed runtime checks, exit 0, zero runtime errors; includes version 1.1.4, protocol 88, Japanese Label3D, ranks, guide and gifts.
- 198 menu combinations fit; tooltips pass, zero runtime errors.
- 51 patched resources match manifest; 14,183 untouched original resources match byte for byte.
- Frozen standalone EXE install/reapply/restore and Steam-update backup migration passed. Unsupported/tampered game protection, Japanese package path, different working directory and no Python/uv on PATH passed. Font: 1007 required codepoints, none missing.
- Main menu, ranked card and agreement screenshots visually checked. No clipped text or missing glyphs. The screenshot fixture's three GLES3 shutdown errors reproduce exactly on the unmodified new game; neither has script errors. Dedicated runtime/layout probes have zero errors.
- Patched PCK SHA256: `424f2be24d44c77d9c281e9fc09e653ccb98cbc5173bc0ec5bd491de6903d167`.
- Local standalone EXE SHA256: `52b072d73d86f9a21c12f83ab5d8d6326a4a12c8027b02d68128222341f1babc`. CI freezes a separate EXE.

Only isolated game copies/save directories were used. Actual Steam files and user saves are unchanged by patch work; actual installation remains the original 1.1.4 PCK. Validation games are closed. No online match was tested.
