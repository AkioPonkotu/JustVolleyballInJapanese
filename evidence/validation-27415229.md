# 1.1.7 / Build 27415229 validation

- Live SteamCMD public build and installed Steam manifest: 27415229; depot 1384962951343744267. Official announcement: https://store.steampowered.com/news/app/5037200/view/1851729137133953
- Rebased recovered scripts onto the current original backup; regenerated deltas, source snapshot and standalone installer. Six previously patched scripts changed upstream. Preserved protocol 91 and new host moderation / rendering behavior.
- Added Japanese labels for ranks page, divisions, profile switching restriction, connection notices and host abuse reports. Rank title rendering uses the existing ranks translation context.
- 54 unit tests passed. Generated PCK runtime: 50 checks passed, zero runtime errors. Frozen EXE --verify-package and payload/source snapshot verification passed.
- Isolated saves and a disposable game copy used for local windowed checks: main menu, ranked screen, ranks page and ranked terms. Ranks and divisions fit and render in Japanese. Visual process reported a GLES texture RID leak at exit; no script errors observed.
- Full frozen installer install/restore verification was blocked by the existing user game process (E:/SteamLibrary/steamapps/common/just volleyball/volleyball.exe). It was left running. Actual installed game, loader and saves were not modified. No online match tested.
- Local distribution: dist/just-volleyball-ja/JustVolleyballJA.exe (ignored build output). This run pushes source/payload changes, not a GitHub release.
