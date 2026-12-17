# v0.4 integrated Draft QA checkpoint (refreshed 2026-12-16)

This branch is **not a release** and does not imply a human PASS. It tests the currently accepted modernized modules together without merging their feature Draft PRs into `main`.

## Included implementation sources

- Settings / incremental updater: #110 exact head `c0b1230c5f1906b7e8347a61e2cbd106d81ac198`; accepted Settings layout, metadata-only stable checks, explicit SHA-verified delta install, shared `ModernThemeController`.
- Text Cleanup: #111 exact head `483064ad48fb7e4c7ec2c82c102c208e2ed80335`; accepted #116 image-first workspace, compact inspector, bottom Filmstrip, manual ROI and source-preserving behavior. Integration adds only the required shared light/dark adapter; OCR/model/repair/persistence semantics are unchanged.
- Duplicate Review: clean reconciliation #117 exact head `8c903d0591e035828ba6e6d8febf476b042bf86d`; accepted full-width comparison, large opaque three-state markers, whole-card toggle, bottom group Filmstrip and `完成本组` auto-advance.
- Auto Crop / Composite Split use #110 shared-theme adapters with their existing production semantics.
- English i18n is merged message-by-message from #110/#111/#117. This is a file-level integration refresh, not a Git-history replay.

## Shared theme contract

One persisted `AppSettings.theme = system | light | dark` preference drives Settings, Auto Crop, Composite Split, Duplicate Review and Text Cleanup through the same `ModernThemeController`. Duplicate Review quick-toggle writes back through that controller. Legacy Dataset Review remains outside this styling slice until its own modernization.

## Verification gates

1. Run combined architecture, i18n, Settings, Text Cleanup, Duplicate Review, Auto Crop, Composite and Windows Portable checks on the exact integration head.
2. Text Cleanup real-Qt render covers both light and dark; Duplicate Review retains shared-theme smoke/render coverage.
3. Keep this Draft / HUMAN UNVERIFIED until coherent Windows acceptance.
4. Investigate #112 from existing G:-scoped runtime/Windows evidence first; do not infer the current crash root cause from old v0.3 incidents.
5. Explicit HUMAN PASS and release gate remain mandatory before v0.4 release.

## Boundaries

- UI presentation -> SelectorApplication -> features/infrastructure.
- No original source-image mutation, repeated full Portable/model downloads, or overwrite of v0.3.1.
- Stable updates remain delta-only; no silent full-Portable fallback.
- Text Cleanup existing-box editing, broader Dataset Review modernization and analysis-quality research remain later scopes.


## Visual artifact review

The first integrated Text Cleanup dark render exposed three contrast regressions that automation alone did not classify as failures: the page title, current-region item text and unselected Filmstrip filenames rendered dark-on-dark. Integration-only commit `1ab7f04` corrected those scoped presentation colors without changing Text Cleanup behavior. The regenerated dark real-Qt artifact was manually inspected and confirms normal light text contrast while preserving the accepted layout. Duplicate Review dark render was also manually inspected and showed no corresponding contrast regression.
