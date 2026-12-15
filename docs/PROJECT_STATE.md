# Project State

Canonical current-state entry point. Repository reality and current user instruction override stale summaries.

Repository artifacts describe reality; they do **not** by themselves authorize execution. Current user instruction determines the active implementation slice.

## Repository state

- Repository: `JInghoeg/face-lora-dataset-selector`
- Default branch: `main`
- `main` protection: **ACTIVE** via repository ruleset `Protect main`
- Required checks on `main`: **continuity** + **Merge Gate**
- Force pushes/deletion on `main`: **blocked**
- PR requirement: **enabled**
- Automatic head-branch deletion after merge: **enabled and verified**
- Stable release: **v0.3.1**
- Release target: `9c6195856ae373128092a4dda4a0a945468f6102`
- Windows Portable SHA-256: `ca8bb94cc5970d296b6a49d0bd1619c2832bdea59b1452a61c96512ad4626413`
- v0.3 human QA: **PASS — explicitly accepted 2026-09-25**
- Current release line: **v0.4**
- v0.4 umbrella: **Issue #60**
- Release approval record: `.project/release_gate.json`

Historical repository note:
- current public repository: `JInghoeg/face-lora-dataset-selector`;
- old private/history repository: `JInghoeg/face-lora-dataset-selector-dev`.

## Verified complete

- v0.3.0 recovery PR #54 merged and stable v0.3.0 published.
- Emergency v0.3.1 was published on 2026-10-04 after a reproduced Windows native access violation during initial Dataset Analysis. It carries the queued worker→GUI delivery fix, application-folder-only persistent state/logging, and bundled redistributable Composite / ISNetIS / MI-GAN weights. The official Portable SHA is recorded above.
- v0.3.1 was deployed on the target Windows workstation and the user confirmed normal operation after the corrected packaged-EXE self-test and real application launch. This is real-use verification; do not rewrite it as a generic future HUMAN PASS for unrelated v0.4 behavior.
- Final v0.3 pre-release CI: 10 / 10 PASS.
- v0.3 feature trackers closed after accepted human QA.
- Internal project docs moved under `.project/` by PR #61.
- Root-layout cleanup #62 / PR #63 completed with all affected workflows passing.
- Build/packaging helpers live under `tools/` and `packaging/`.
- Composite proposal/runtime implementation is owned by `src/features/composite/`.
- Chinese + English README switch shipped in PR #64.
- Project-governance hardening PR #67 merged after `continuity`, `Merge Gate`, full Portable and README-sync checks passed.
- `main` protection/ruleset is active and cannot be bypassed by the current user.
- Auto-delete-after-merge was verified on real PR branches.
- Release publishing requires a matching machine-readable approved release gate with explicit HUMAN PASS.
- Historical branch cleanup completed: all 42 stale non-main branches were audited and removed.
- Root Layout Phase 2 (#71 / PR #73) completed: product implementation is consolidated under `src/`, tracked runtime assets under `resources/`, and dependency manifests under `requirements/`.
- Root `app.py` and `text_detector.py` are intentionally tiny compatibility/entry shims rather than product implementation.
- Product architecture baseline is a modular monolith with feature-first boundaries.
- Source-data safety remains the baseline.
- Deferred v0.3 UI-polish Issue #16 was actually implemented and AUTO PASSed before closure; it is not lost carry-forward work.
- Long-operation progress/cancellation, Text Cleanup folder auto-scan, rollback-safe batch repair, shutdown handling and reusable QA workspace were recovered in PR #54 and accepted in v0.3.
- Old v0.3 research items for Valby benchmark, dataset-level recommendation, conditional semantic similarity and model upgrades were carried into v0.4 Issue #60; the 2026-09-25 audit restored two details that had been omitted during migration: disentanglement value where justified, and the quality-first rule for bundling required redistributable default models.
- Carry-forward audit on 2026-09-25 found one missing high-confidence product mainline: whole-product UI/UX modernization. It is now restored as Issue #75 and linked from #60.
- Accepted-plan / execution-authorization continuity hardening is complete via Issue #76 / PR #77: future directions now have canonical status, plan-impact metadata is gated, and product/runtime PRs must record current-user execution authorization.
- PR #78 merged at `016ff44a799e6ab95046a15a7cbd2f3dce55f631`: the research-only GPU benchmark harness and cost note are now on main. It also includes a continuity-gate bug fix that scopes State impact matching to the full Yes/No state-choice text. No production GPU provider decision was made.
- PR #95 merged at `2cec63d3aa5d8dc05c73aa23133dc13f7ee05b59`: portable application settings and the shared `Auto / GPU / CPU` ONNX provider policy are now on `main`; feature ONNX sessions route through the infrastructure layer with mandatory CPU fallback.
- PR #98 merged to `main` at `07342cc337e31ed66184c2a36ff64436c79a3595`: the separate Python 3.12 `onnxruntime-directml==1.24.4` profile builds and packages successfully, all seven project ONNX models pass shared-session/fallback validation, silent ORT-managed GPU→CPU fallback is recorded correctly, and the packaged EXE self-test passes. The universal CPU Portable is 622.3 MB uncompressed versus 647.9 MB for DirectML (+25.6 MB / ~4.1%). This is deployment/fallback evidence, not target-RTX performance evidence.
- PR #99 prepares the final self-contained DirectML target checkpoint: source CPU/DirectML workers, the dedicated PyInstaller checkpoint, packaged CPU worker, packaged DirectML/fallback worker, and ordinary Portable checks all pass in CI. The disposable checkpoint is 660.6 MB uncompressed / 423.7 MB compressed and installs no Python, Conda, CUDA, Windows ML, or system EP; all generated evidence stays inside its own `checkpoint-results` folder.

## In progress

- v0.4 scope is tracked under Issue #60.
- **2026-11-21 state recovery:** repository reality is newer than the previous Current objective. PR #110 (Settings + stable incremental updater) and PR #111 (Text Cleanup review UX) are active Drafts with green automated coverage; both remain HUMAN UNVERIFIED for visual/product acceptance.
- Duplicate Review production PR #90 remains Draft / HUMAN UNVERIFIED. Its visual direction was accepted in prototype #88, but the current production render still requires explicit review. The latest production branch also contains the later full-group auto-advance and large three-state image-card selection fix recorded on 2026-11-08.
- Composite Split production PR #93 is **merged and HUMAN PASS**; prototype #91 remains the accepted visual reference. Do not regress its reduced text-density / ROI interaction language.
- Issue #112 records a current report of frequent unexpected exits in a deployed v0.4 QA Portable. Exact build/root cause is still unknown; if reproduced it is a release blocker.
- Draft PR #113 is an **internal integration-development branch only** combining current Settings/Text Cleanup/Duplicate QA work. It is not a user QA handoff, release candidate, visual approval, or evidence that v0.4 is complete.
- Visual-only PR #115 is the current Settings layout review candidate based on #110; no production `src/` changes and HUMAN UNVERIFIED.
- Visual-only PR #116 is the current Text Cleanup layout review candidate based on #111; no production `src/` changes and HUMAN UNVERIFIED.
- Composite Split production PR #93 received explicit HUMAN PASS and was merged to `main` at `472cbb1b81c549ac6fa04d987bd9a2d1f564b386`.
- Incorrect Dataset Review v2 prototype PR #94 was closed unmerged and is non-canonical; production `src/` was not changed by it.
- Duplicate Review production PR #90 remains Draft / HUMAN UNVERIFIED and intentionally unmerged until the user explicitly returns to that checkpoint.
- Draft PR #74 is historical/non-canonical and is superseded for current Text Cleanup UX work by Draft PR #111; do not revive #74 as the active implementation.
- Draft PR #97 (Windows ML / NvTensorRtRtx research) is closed unmerged. Target-workstation evidence confirmed NVIDIA catalog discovery on Windows build 26200, but Python framework-dependent deployment plus system-managed EP acquisition was too fragile for the current true-Portable goal.
- Issue #55 remains the optional acceleration research tracker. Its original RTX 5080 DirectML hang was isolated to the legacy eDifFIQA-T export and **resolved** by the SHA-pinned official re-export in PR #106; other model acceleration research and full-workflow throughput are separate, non-blocking topics.
- The self-contained CPU-vs-DirectML target-performance checkpoint from PR #99/#100/#101 is retained as research tooling, but its diagnostics are now known to be insufficient for root cause: it emitted “provider setup finished” before creating any DirectML session, and it did not distinguish session creation from first Run for individual models.
- PR #105 completes the repository-side DirectML root-cause probe: per-model/per-phase subprocess isolation, raw ORT vs shared-runtime comparisons, targeted metacommand/graph-optimization retries, explicit adapter trials only when the small sanity model fails, and a dual-session Ranking scenario that keeps eDifFIQA alive while creating/running 3DDFA. The diagnostic build/feed/drop-in automation passed and the first target-machine root-cause run was completed; results are recorded immediately below.
- The first target root-cause report is now available: YuNet, 3DDFA, Composite person/head, OCR, ISNetIS and MI-GAN all create and run through DirectML successfully on the RTX 5080; only eDifFIQA-T fails on first `session.run()`. The native error signature is `MLOperatorAuthorImpl.cpp(2853)` / HRESULT `0x80070057 (E_INVALIDARG)` and Python mis-decodes the provider error as `UnicodeDecodeError`. SessionOptions `batch=1` is not a fix: it causes DirectML initialization to fail and ONNX Runtime to rebuild CPU-only unless fallback is explicitly disabled.
- **PR #106 — completed eDifFIQA-T DirectML production repair, expected merged state**: the legacy `view(input.size(0), -1)`/ONNX `Reshape[-1,512]` export was replaced by the official 2026 eDifFIQA-T `Flatten` export at `resources/models/ediffiqa_t.onnx`, SHA-256 `7a83be63e6583ec5800fa0762e219b65b4b9f1721c4d210bfe2f16c0478832bb`. The shared v0.4 provider policy and modular feature implementations remain unchanged; CPU parity on 106 deterministic test tensors, pinned model provenance/licenses, source and packaged model checks, and Portable/DirectML regression all pass. The real target RTX 5080 profile proves DirectML executes 147 Conv and 9 Gemm kernel events across three inference runs, while CPU executes three `Gelu` nodes. A separate benchmark measured 30 warmed inference calls/provider: CPU 2.51120 ms versus mixed DML 1.25995 ms median (`1.9931×` ratio), max output difference `1.1920928955078125e-07`. **The eDifFIQA GPU compatibility and bounded model-level performance gates are met.** PR #106 may merge without whole-dataset throughput testing; no app-wide acceleration or full v0.4 human UX acceptance is implied. Research scripts remain in `tools/`, product model/runtime assets in `resources/`, not scattered into app modules. Any later end-to-end performance study is non-blocking optional research under Issue #55.

- Background Composite → Auto Crop enrichment remains merged. The DirectML eDifFIQA blocker is resolved by PR #106; full Settings UI and other v0.4 surface decisions remain deferred until the user explicitly selects that slice, rather than blocked by another eDifFIQA performance gate.
- PR #103 completes the repository-side background enrichment slice: application-owned Composite → Auto Crop planning, a low-priority streaming Qt worker, GUI-thread state application, review-while-scanning behavior, deterministic background restart/shutdown handling, deferred Composite-output incremental analysis to avoid CPU contention, and lightweight Dataset Review crop-state labels. Python 3.9/3.12 UI regression, architecture, feature boundaries and Portable automation are green. The behavior remains HUMAN UNVERIFIED for the later coherent v0.4 checkpoint.

- **Historical second target-probe instrument error (2026-11-06)**: the official-model DML session completed three `session.run()` calls and wrote an ORT profile, then the probe's `append_event(progress, "profile_saved", path=...)` logger bug produced a misleading `strict_directml_fail`. The logger was fixed and the already-written profile recovered without another GPU run. This failure was not a model/runtime inference failure; the recovered DML Conv/Gemm proof is recorded immediately below.

- **Verified RTX 5080 DML core execution from the uploaded saved ORT profile (2026-11-07; source workflow run `42235496927`, commit `9dd48e94`, official model pinned SHA `7a83be63e6583ec5800fa0762e219b65b4b9f1721c4d210bfe2f16c0478832bb`)**: three complete model inferences; 315 executed DmlExecutionProvider kernel events, including 147 Conv and 9 Gemm (**156 DML core compute events**); 3 CPUExecutionProvider `Gelu` events (one per inference). This rules out CPU-only inference and demonstrates real GPU computation; it **does not** establish a fully GPU-only graph, wall-time benefit, or product-level end-to-end acceleration. The old recovery result `profile_does_not_prove_gpu_compute` was a false negative caused by conflating DML core proof with a blanket no-CPU-arithmetic gate. On Draft PR #106, keep two separate conditions: `gpu_compute_verified` from executed DML math, and a bounded `production_mixed_execution_accepted` gate allowing only the observed CPU Gelu pattern for this exact pinned model; reject CPU-only and unexpected CPU arithmetic. Full product performance, ranking integration and release still HUMAN UNVERIFIED. Issue #55 records the evidence and the correction.

- **2026-11-07 real target performance PASS (RTX 5080)**: one-command benchmark returned from exact-head probe workflow `42256456795` (commit `10be0fd2`, pinned official eDifFIQA-T model SHA `7a83be63e6583ec5800fa0762e219b65b4b9f1721c4d210bfe2f16c0478832bb`). Five warmups + 30 timed CPU-only vs DirectML-mixed `session.run` calls per provider on identical model/inputs: CPU median **2.51120 ms**, DML median **1.25995 ms**, **1.9931×** median inference speed ratio; P90 CPU 9.84775 ms vs DML 1.95573 ms; CPU session creation 27.394 ms vs DML 57.893 ms. Maximum CPU–DML output absolute difference **1.1920928955078125e-07** (allowed 0.001). DML preflight profiled 105 DML kernels (49 Conv / 3 Gemm) plus one real CPU Gelu. Real DML compute and this bounded **model-level** latency improvement are VERIFIED on target; **full application/data-scan throughput, startup trade-off, and UX are NOT VERIFIED**. Multiple timing outliers affect means. One-command wrapper had contradictory default top-level GPU flags even with `benchmark_pass`; nested preflight was correct and the wrapper has been repaired in Draft PR #106 to project the evidence correctly. Do not ask for a repeat GPU compatibility or benchmark run simply to fix metadata; keep target report as historical proof. Issue #55 records sample details.

- **2026-11-07 urgent standalone v0.4 Composite Split QA (authorized by user, separate from releases):** user is processing a Luna/TFD character LoRA dataset in the older v0.3.1 Portable and needs the already-merged PR #93 manual Composite Split UI right now. The one-command `tools/qa-luna-composite.ps1` uses existing successful Windows Portable CI artifact run `42382490831` (artifact `13578236484`, overlay `13577229815`) and deploys into isolated `G:\\FaceLoRA-Luna-v04-QA`. It prefers a verified *copied* `G:\\FaceLoRA-QA` runtime + 11MB overlay when compatible; otherwise it downloads the exact archived full Portable, checks nested SHA-256, verifies the pinned eDifFIQA model, runs the packaged EXE self-test, then launches the standalone GUI. No GitHub CLI, Python install, release publishing or source dataset rewrite. The old Portable is never moved or overwritten. The v0.4 Combo Split UI includes move/resize split boxes, draw new ones, delete/reset, per-image redetection and manual entry. **HUMAN UNVERIFIED** until the user actually runs the isolated candidate. Accepting a split in the app itself moves its source composite into `_CompositeSplit_Originals`; explain before use.

## Current objective

**2026-12-16 active phase: Settings visual-to-production is repository-side complete; reconcile Duplicate Review cleanly, then refresh the internal v0.4 integration branch. v0.4 is not complete and no user Portable QA is requested yet.**

1. Keep the accepted small-module UI sequence from #75. Do **not** restart the rejected broad Dataset Review shell redesign (#83/#84, reverted by #87).
2. Existing accepted visual references remain Auto Crop Fluent/Filmstrip and Composite Split prototype #91 / production #93.
3. Text Cleanup visual prototype #116 has explicit HUMAN PASS. Production #111 at `483064ad` carries the accepted image-first layout and passed its standalone production render / Python 3.9+3.12 / i18n / Portable regressions. Keep #111 Draft / HUMAN UNVERIFIED for later integrated real-use acceptance.
4. Settings visual prototype #115 now has explicit HUMAN PASS in Light and Dark. Production #110 at exact head `c0b1230c5f1906b7e8347a61e2cbd106d81ac198` carries the accepted Fluent layout and a shared `ModernThemeController`.
5. The single persisted modern-UI theme preference remains `AppSettings.theme = system | light | dark`. Settings resolves/applies it immediately; Auto Crop and Composite quick toggles write through the same controller. Legacy Dataset Review is intentionally outside this styling slice and must consume the same interface when its later redesign begins.
6. Exact-head #110 validation completed with **17 SUCCESS, 0 FAIL**: Settings real Light/Dark renders, Stable Incremental Updates, Python 3.9/3.12 i18n + packaged catalog, Auto Crop / Composite regressions, Architecture, Windows Portable and the other bounded feature gates all passed. Stable-updater behavior remains unchanged.
7. Duplicate Review production #90 still carries the accepted visual implementation but its historical branch diverges from current `main` (ahead 23 / behind 14). Reconcile only the five bounded changed surfaces rather than blindly rebasing the historical branch: production widget, production smoke, workflow, translations and canonical state/provenance.
8. Internal integration #113 remains green at its previous exact checkpoint `0179255be5a334ebc0a8b2b109bc19e3652765f5`, but it predates the final shared-theme Settings implementation. Refresh it only after Duplicate reconciliation and current Text Cleanup are connected to the same theme interface.
9. #112 remains an unresolved v0.4 Portable crash report and a release blocker if reproduced.

## Accepted future directions

This section is the compact recovery index for user-confirmed work that is **not the current authorized implementation slice**. Detailed scope remains in the linked Issues.

- **ACCEPTED PRODUCTION UI:** Composite Split production PR #93 has been merged after HUMAN PASS of prototype #91; its integrated build still has deferred human QA. Duplicate Review production PR #90 remains Draft/HUMAN UNVERIFIED by explicit user choice. The rejected #83/#84 main-shell candidate remains fully reverted by #87, and the broad main Dataset Review redesign remains paused.
- **ACCEPTED — NOT SCHEDULED:** remaining real-use Text Cleanup UX/quality backlog (#59), including review navigation/wording/manual-box discoverability/existing-box editing/real-example detection-quality work. #56 is a focused sorting item, but Draft #74 is not adopted merely because it exists.
- **ACCEPTED — NOT SCHEDULED:** Valby v0.2 vs v0.3 benchmark, frozen Benchmark v1, dataset-level coverage/redundancy/marginal-value/disentanglement-value/per-sample explanation work carried by #60; validate dataset-level logic before making it default.
- **CONDITIONAL RESEARCH — NOT SCHEDULED:** semantic-similarity review only if it adds value beyond Duplicate Review; model upgrades only against confirmed selector failure modes with license/redistribution review (#60). If a model is required for the default product path and redistribution is permitted, do not drop it merely to reduce Portable size when that would reduce quality.
- **EVALUATE ONLY — IMPLEMENTATION NOT AUTHORIZED:** optional user-selected/manual Auto Crop entry point for missed crop-worthy images (#59). The user explicitly said to assess cost and not implement it yet.
- **DEFERRED / NON-BLOCKING:** real README product screenshots and public-facing screenshot polish (#57).

Execution ordering among these directions is intentionally **not inferred here**. The current user instruction selects the active slice.

## Blockers / uncertainties

- Text Cleanup false-positive / false-negative behavior needs real-example evaluation before threshold/model changes (#59).
- The shipped legacy eDifFIQA-T DirectML incompatibility is resolved by PR #106 and actual RTX DirectML kernel profiling. Optional broader GPU performance tuning under Issue #55 remains non-blocking; the measured single-model 1.99× inference ratio does not establish whole-product speedup.
- Whole-product UI/UX modernization needs bounded surface-by-surface design decisions; #75 does not authorize a broad rewrite.
- README screenshots remain non-blocking documentation work (#57).
- The root `text_detector.py` compatibility shim is intentionally retained until a deliberate compatibility/deprecation decision is made.

## Human QA debt

- **v0.3: none.**
- Issue #72 — src-layout migration interactive startup/resource checkpoint (HUMAN UNVERIFIED; deferred to the next v0.4 checkpoint unless automation exposes a blocker).
- #80 carry-forward behavior is **HUMAN UNVERIFIED on the v0.4/src-layout build** until the next coherent v0.4 checkpoint. v0.3.1 itself was real-use verified; do not infer that verification automatically covers the newly ported src-layout build.
- Duplicate Review production PR #90 is **HUMAN UNVERIFIED** despite green automation; the user explicitly deferred that HUMAN PASS while continuing the UI project.
- Composite Split prototype #91 is HUMAN PASS and closed unmerged as visual reference evidence.
- Composite Split production PR #93 received explicit production HUMAN PASS and is merged; later integrated v0.4 behavior remains separately HUMAN UNVERIFIED.
- eDifFIQA-T GPU compatibility: **target RTX core math / bounded model performance REAL-DEVICE PASS (2026-11-07)**, including disclosed single CPU `Gelu` per inference; historical first-check strict CPU-helper rejection was a test policy error. The integrated v0.4 app experience remains **HUMAN UNVERIFIED** until a coherent product checkpoint. No need to rerun this standalone GPU probe.
- PR #103 background enrichment is HUMAN UNVERIFIED. Non-destructive automated coverage should land first; do not interrupt the user for per-fix QA unless automation exposes ## Next action

1. Build a clean Duplicate Review reconciliation from current `main` using the accepted #90 production widget/tests without replaying its 23 historical commits. Preserve current `main` translations/state and merge only Duplicate-specific additions.
2. Make Duplicate Review accept the shared modern theme controller by contract/duck typing while retaining its standalone light/dark fallback; no duplicate algorithm, ranking, persistence or schema behavior changes.
3. Run real production Duplicate renders and Python 3.9/3.12/Portable regressions on the clean reconciliation.
4. Refresh internal integration #113 with exact #110 Settings/shared-theme source, #111 Text Cleanup production, and the reconciled Duplicate implementation. Bind current Text Cleanup and Duplicate to the same controller; merge shared catalogs rather than replacing them.
5. Only after the bounded modernized surfaces are integrated should #112 stability evidence and a coherent Windows human-QA candidate be prepared. Reuse existing G:-scoped assets and avoid repeated full Portable/model downloads.

e Review #90 against current `main` deliberately because its old branch diverges; do not blindly merge the dirty PR.
4. Before any v0.4 release or unified user Portable QA, investigate #112 from the exact existing G:-scoped QA build/log evidence. Reuse existing assets and avoid repeated full Portable/model downloads.

## Do not repeat

- Do not infer human QA PASS from ambiguous wording or green CI.
- Do not publish a release without a matching approved release gate and explicit human acceptance.
- Do not write normal changes directly to `main`.
- Do not describe temporary pre-merge state as canonical post-merge state.
- Do not duplicate current state in HANDOFF or permanent workflow docs.
- Do not hardcode current-release Issue numbers into permanent process documentation.
- Do not scatter feature implementation/runtime files back into repository root.
- Do not move path-sensitive files without updating CI/scripts in the same change.
- Do not let continuity automation point at dead historical branches.
- Do not declare “nothing remains” after checking only open Issues/PRs; audit governance invariants and closed trackers with deferred/future items.
- Do not stop for manual QA after every bounded non-destructive fix; accumulate HUMAN UNVERIFIED items to a checkpoint unless risk requires immediate testing.
- Do not use chat summaries as a substitute for repository state.
- Do not let an accepted future direction disappear when a release/umbrella/roadmap closes; perform the carry-forward audit.
- Do not treat an Issue, backlog entry, branch, Draft PR, PROJECT_STATE “next action”, or previous-agent activity as execution authorization.
- Do not treat a closed Issue as proof that every deferred/unchecked item inside it was completed; verify its disposition and successor tracker.

## Authoritative trackers

Current:
- #60 — v0.4 umbrella / accepted scope
- #75 — whole-product UI/UX modernization
- #59 — UX/quality backlog from accepted v0.3 QA
- #56 — Text Cleanup review sorting
- #55 — optional further GPU acceleration research; **eDifFIQA DirectML fix is complete in PR #106, no longer a blocker**
- #57 — README screenshots
- #72 — HUMAN UNVERIFIED src-layout migration interactive checkpoint

Non-canonical existing work:
- Draft PR #74 — historical Text Cleanup implementation; superseded by current Draft #111, do not revive as active work

Accepted visual reference / pending production QA:
- Draft PR #88 — Duplicate Review visual prototype/reference evidence
- Draft PR #90 — Duplicate Review production implementation; all latest automated gates PASS, but HUMAN UNVERIFIED and intentionally unmerged

Accepted Composite visual reference:
- PR #91 — HUMAN PASS visual prototype; closed unmerged as reference evidence

Merged Composite production work:
- PR #93 — Composite Split production implementation merged to main; integrated experience remains HUMAN UNVERIFIED pending the v0.4 production checkpoint

Rejected / corrective history:
- #83 / PR #84 — rejected Dataset Review UI candidate
- PR #87 — completed rollback of #84 on `main` at `3b7e13d0497c2c0f0dcc8a466954a2561a104ae6`

Completed baseline:
- #80 / PR #81 — v0.3.1 stability baseline carried into v0.4/main; merged at `89be1d8aa6f24e87131ce81343297309ba748ed8`
- PR #54 — v0.3 recovery implementation
- Issue #17 — v0.3 consolidated human QA
- PR #61 — internal documentation hygiene
- Issue #62 / PR #63 — repository root-layout cleanup
- PR #64 — bilingual README
- Issue #65 — docs-only Portable-build optimization
- Issue #66 / PR #67 — project-governance hardening
- Issue #68 — historical branch cleanup + auto-delete policy
- Issue #71 / PR #73 — Root Layout Phase 2 / src-layout consolidation
- Issue #76 / PR #77 — accepted-plan / execution-authorization continuity hardening
