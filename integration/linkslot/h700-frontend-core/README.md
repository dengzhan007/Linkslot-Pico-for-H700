# H700 no_std Linkslot frontend business crates

This is the persistent Rust business/runtime extraction for the H700/LK port. The extraction history includes Linkslot 1.0.36 and 1.0.45 work; the **currently validated overlay target remains Linkslot main 1.0.49**. Its source snapshot is pinned at archive commit `6122c8f2357ecae43295fdb1a158ff5ef7488325`, originating from GitCode main commit `b84f37f1a6259a625e9095279dd132f5ef2116af`. The latest read-only source archive is now `upstream/linkslot` @ `608cb37e2cb0582296a06df35f706d39aba37233` (main/test 1.1.15, DEV 1.1.18); it is an audit candidate, not the active overlay pin. Extracted business crates retain per-crate source provenance; see [the 1.0.49/1.1.15 impact audit](../../../docs/linkslot-1.1.15-target-impact-20261201.md).

## H700 product platform allowlist

The H700 product supports **GBA, GB and GBC only**. `Platform::H700_VISIBLE` is the authoritative device-facing allowlist. Use the product-safe helpers rather than the general compatibility lookups:

- `h700_machines()` supplies the only machine rows a shelf or scanner may enumerate.
- `h700_machine_by_dir(dir)` resolves only `Games/GBA`, `Games/GB` and `Games/GBC`; other platform directories return `None`.
- `h700_linkslot_cores_for(platform)` filters only the pinned Linkslot `CoreSpec` metadata: GBA → mGBA/gpSP/armGBA; GB/GBC → mGBA; every other platform → empty. This is **not** the final H700 static-core catalogue. The project core policy in [emulator-save-compatibility.md](../../../docs/emulator-save-compatibility.md) remains GB/GBC: Gambatte default, mGBA optional; GBA: mGBA default, gpSP alternative, armGBA candidate. The future H700 Core ABI registry/UI must layer that product policy on top rather than treating Linkslot's `CoreSpec` as the complete device core list.

Device UI, ROM scanning, search, per-platform settings and core pickers must use these H700-specific functions. Do not enumerate `Platform::ALL`/`MACHINES` or call the general `by_dir()` / `cores_for()` APIs to generate product-visible entries.

The pinned 1.0.49 CI overlay also patches the actual isolated Linkslot App paths: shelf construction, ROM scanning, peer-follow platform lookup, collection import/export, Web ROM metadata/browser-play platform parsing, Web save listing and save-file path validation. Its runtime workflow tests these App/Web boundaries and compiles the complete Frontend. The generic Web file manager deliberately remains a raw card-level browser; it does not add ROMs to the library or make unsupported platforms launchable.


The wider six-entry `Platform` enum and `MACHINES` table remain in this extraction to preserve existing `slot.state` indices and configuration compatibility. FC, SFC and MD are retained metadata only and must remain absent from the H700 product UI and game library. Arcade, NeoGeo, FBNeo and dynamic platform-pack support are outside the H700 product scope. Host regressions assert the exact three-machine catalogue, reject non-product directories, restrict per-platform core choices and keep legacy indices FC=3, SFC=4, MD=5 stable.

## Crates

| Crate | Extracted responsibility | Device-side boundary |
|---|---|---|
| `slot-input` | Linkslot button vocabulary, raw events, gesture state machine and action mapping | Includes H700 Input Service v1 adapter and a generic pre-gesture remap hook. C supplies ordered button edges; fixed raw-event storage and one preallocated Action buffer are reused per poll. |
| `slot-remap` | Linkslot-compatible control bindings, per-platform configuration parsing, bounded read/write capability seams and fixed-capacity remapping | Read-only `ControlsConfigReader`; optional `ControlsConfigWriter` requires atomic replacement; exact config path, diagnostic fallback and no input-edge allocation. Serialization uses `alloc` after heap initialization. |
| `slot-model` | Machine/core registry, platform metadata, battery/charge types and directory constants | Filesystem helpers are behind optional `host-compat`; LK uses `--no-default-features` and H700 VFS services. |
| `slot-frontend-state` | Generic `FacesLang<L>` resource-build state plus `GamePowerLedState` game-activity transition state | Worker threads and texture generation stay in the caller. LED state emits one C-service request per game start/exit transition; it does not perform MMIO. |
| `slot-core-picker` | Generic `CorePicker<C>` selection and animation state machine | Preserves single-core information-only behaviour, two-core hop and 1.0.45 three-position slot1/slot2/tray behaviour. |
| `slot-link-state` | `SLK1` paired-GBA save-state codec and BIOS identity comparison | Validates two length-prefixed states; BIOS inspection borrows its source slice. |
| `slot-link-kind` | GBA cable/wireless classification and Libretro serial-option mapping | Preserves the wireless table, clean retail Pokémon exception and ROM-hack cable fallback. |
| `slot-video-mode` | `VideoMode` values and normalized source-frame crop geometry | Allocation-free parse/crop policy; INI access stays in the host wrapper. |
| `slot-rom-id` | SHA-256 ROM identity, fixed-width hex conversion and incremental `RomHasher` | Pure hashing is `no_std`; file/stream acquisition stays in the host/VFS wrapper. |
| `slot-game-search` | Pinyin IME candidate index, ranking/pagination and cross-platform game-name hits | Injected `PinyinProvider` and generic platform identifier; scanning and dictionary storage stay outside. |
| `slot-hold-state` | Timed hold progress, completion and release-fade state | Generic `no_std` state machine; owner retains allow/deny policy and final action. |
| `slot-cpu-performance` | Rust client for the versioned H700 CPU Performance Service | Requests policy modes only; the C service owns evidence gates and hardware decisions. Runtime hardware writes remain disabled. |
| `slot-i18n` | Generated translation bindings from the pinned Linkslot translation sources | Generated during CI; locale loading and filesystem ownership stay in the platform layer. |
| `slot-quick-menu` | Quick Menu page/row catalogue, hierarchy, labels, key navigation and resume-action mapping | Pure presentation/navigation data; executing a row remains an application/service responsibility. |
| `slot-lk-runtime` | Cooperative single-core event-step loop joining monotonic time, H700 input, Linkslot controls remapping and an application action handler | Caches controls-default state on load/update; remaps input before Gestures, dispatches actions, then ticks the application once. It does not schedule threads, own VFS/display/audio/core services, or perform MMIO. |
| `slot-app-router` | Pure Quick Menu, SearchResults and SearchKeyboard action routing from upstream `Action` values to typed app commands | Handles only an already-active matching phase; UI cursor, IME/query/candidates, SearchHit and all side effects remain App/UI-owned. |

The persistent workspace contains **16 packages**, including the LK event-step runtime and Quick Menu app router. They are built in host mode and checked with `--no-default-features` for both AArch32 and AArch64; packages that own bounded collections use `alloc` and must not be initialized before the LK heap and approved memory arena. The H700 target must not call allocation-bearing interfaces until the LK heap and approved memory arena are initialized. `slot-model` host path helpers require its default `host-compat` feature; freestanding builds use `--no-default-features`. The `slot-core-picker` crate uses the small `libm` dependency; `slot-rom-id` uses no_std `sha2`; `slot-app-router` depends only on in-tree `no_std` crates. No new third-party runtime dependency was added.

`slot-remap` is a workspace member with host plus AArch32/AArch64 `no_std` coverage. Its `Controls` model follows Linkslot 1.1.15 per-platform file semantics while keeping the H700 UI allowlist at GBA/GB/GBC. The H700-scoped resolved controls map (only GBA/GB/GBC rows; legacy SFC/MD rows remain preserved in the source config but cannot affect runtime inputs) is now wired through `H700GestureInput::poll_actions_with()` and `slot-lk-runtime::H700EventLoop` before the Linkslot gesture state machine. Resolve `Controls::effective_h700(platform)` once when entering a game (reject non-visible platforms); the runtime caches whether the map is the stock identity map and refreshes that flag only when controls are replaced. `Remap` stores physical/logical pairs in a fixed 14-entry table and performs no heap allocation on input edges. An explicit `none` row suppresses its default physical key unless another configured row claims it; if that key is also a chord modifier, it is tracked silently without generating a game-button event. Modifier priority mirrors the upstream remapper; `Modifier::Menu` remains unarmed like the current upstream path. The no_std crate exposes separate `ControlsConfigReader` and `ControlsConfigWriter` capabilities for the exact upstream `linkSlot/Config/controls.txt` path. Read-only backends can load through caller-owned scratch memory and receive diagnostic default fallback; only a backend with atomic-replace support implements the writer (and the combined `ControlsConfigIo` marker). The current H700 FAT/Libretro VFS backend is read-only, so it can never satisfy the writer contract; no H700 controls file adapter or full App Settings UI is connected yet. The 17-key GPIO map, snapshot-to-edge mapper and read-only PA_DAT/PE_DAT sampler exist with host/mock tests, but the sampler is not called from LK startup/main and has no poll scheduler or debounce policy. Do not call allocating string serialization before the approved LK heap is ready.

## C/Rust boundary and current limits

The H700 input service is a versioned C ABI with a 64-entry C FIFO. The queue currently supports one execution context only; it is not ISR-safe or multi-producer safe. Rust `H700GestureInput` allocates a 72-action buffer once at construction; the maximum 32-event batch plus timer actions fit without per-poll growth. The remap hook is generic and allocation-free. The C-side GPIO map and read-only PIO one-shot sampler exist and are mock-tested, but are not connected to the LK runtime input-service producer; no LK polling cadence or debounce policy is active. Separately, an RG34XX-only PI12 work-LED service now exposes a narrow C ABI; Linkslot `Session` calls it only on game-phase transitions.

The Rust business crates do not perform MMIO, read physical clocks, mount storage, own framebuffer memory or drive display/audio hardware. PI12 writes remain in the target-owned C LED service; Rust carries only the transition state and calls the service ABI. `slot-lk-runtime` is now part of the persistent workspace and supplies a tested cooperative time/input/action/tick loop, but it is only the runtime floor: the full `slot::App` graph, Linkslot VFS/backend lifecycle, display/scanout, audio and static-core run loop are not yet connected into a bootable LK application. Filesystem workers, network/WebDAV, SQLite, dynamic loading and the full artwork/font stack remain later work.

The temporary integration overlay does not modify the upstream archive. CI fetches the exact centralized 1.0.49 pin (`6122c8f2357ecae43295fdb1a158ff5ef7488325`) and injects the extracted crates into that isolated workspace. The latest post-allowlist runtime-slices run [#46581653505](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46581653505) also passed both jobs, including the exact-pin checkout, H700 no_std tests, upstream input/model regression, full Frontend overlay compile and AArch32/AArch64 input ABI checks. The focused CI workflow [H700 Linkslot runtime slices](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/workflows/h700-linkslot-runtime.yml) runs host tests and AArch32/AArch64 `no_std` checks for every persistent workspace member (now including `slot-lk-runtime` and `slot-app-router`), upstream input/model regression, and complete `slot` Frontend compilation with renderer and business overlays. The focused runtime-slices run [#45745328247](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45745328247) **passed** after the priority-safe App::apply overlay patch. It validates host tests (default and no-default features), armv7a-none-eabi and aarch64-unknown-none checks, upstream input/model regressions, complete Linkslot 1.0.49 Frontend overlay compilation, CPU Performance QuickRow fail-closed tests, and C input ABI/queue host + AArch32/AArch64 checks. All 23 app-router tests and the three event-step tests run in both workspace host test modes. Full feasibility [#45746788491](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/45746788491) passed 75/75 job steps, including H700 read-only VFS multi-handle regression, VFS v3 negotiation from inside mGBA retro_init(), mGBA VFS/newlib build, static API archive linkage and AArch32 LK-as-BL33 layout probe. These are host/cross-build results, not a bootable LK image. The App::apply source patch is applied and compiled in a temporary, snapshot-pinned CI checkout; the immutable upstream/linkslot branch is not modified and the live LK main loop is not yet running. The broader feasibility run remains a separate check.

## Upstream provenance

| Upstream file | Git blob |
|---|---|
| `crates/slot-input/src/lib.rs` | `3202a9544fa84f6f28305fd3244f74287528ae33` |
| `crates/slot-input/src/gesture.rs` | `bad8f8705a0e9ee72aec656257536bf482d81ca9` |
| `crates/slot-input/src/raw.rs` | `97d993096b6fa25aab158cb667f9e460a2738882` |
| `crates/slot-model/src/lib.rs` | `640c96fb48eaa4cd811a4439a51133816e77a9ac` |
| `crates/slot-model/src/core.rs` | `d7fe752e7968d00dafaa3dbadacf2a749580a64e` |
| `crates/slot-model/src/layout.rs` | `95e0e7c78b8be8be9aa4e1eef554a05bf91290a2` |
| `crates/slot-model/src/machine.rs` | `45d7e243d5631344613031c66fe9f2638959f85e` |
| `crates/slot-model/src/power.rs` | `45274f94c281815ef114676e7ddb299ab3b65d19` |
| `crates/slot/src/frontend.rs` (`FacesLang`) | `6b6a99fd33a433a0d2aeacbe5da4efdb282f586b` |
| `crates/slot/src/core_picker.rs` | `a46bfc6afa8757edd5a3254e74dad9ddcc0193c8` |
| `crates/slot/src/link_state.rs` | `4977eb3c563fb3d7b8fede8638b0b96c1fd36502` |
| `crates/slot/src/link_kind.rs` | `df8cccd1c78b7c88a53e11128c630ff0bfc05ecb` |
| `crates/slot/src/video_mode.rs` | `6cf21c2cae7fecfb2c090ab8c726fabf38442838` |
| `crates/slot/src/rom_id.rs` | `2479194beb9a055ad064fbab39009c4c4a0a4337` |
| `crates/slot/src/game_search.rs` | `167bc3d03ca02db7ec2cbe5f132b7a3ad5f3603b` |
| `crates/slot/src/app.rs` (`FolderHold`) | `74401b9599b24bdfacef4bd913f96e8de8d88bf1` |

The generic `FacesLang` state machine has six tests. The H700 `CorePicker<C>` has twelve tests covering open timing, navigation, edge refusal, reversal continuity, single-core behaviour, two-core write outcome, three-position layout validation, active-vs-highlight state, direct slot selection, tray/slot2 swap, initial tray normalization and invalid-layout fallback. The paired-state codec has seven tests; link-kind policy has eight; video-mode parsing/cropping has six. The input adapter and gesture bridge have host regressions covering event order, bounded draining, invalid service tables, menu long-press and power long-press behavior. Every package is checked for both `armv7a-none-eabi` and `aarch64-unknown-none`.
The ROM identity crate has four tests for the standard SHA-256 vector, upper/lowercase hex round trips, malformed hex rejection and incremental-versus-single-buffer equivalence. The host wrapper retains the original file/reader tests.
The game-search crate has four host tests for full pinyin and initials, cross-platform hits, candidate pagination, empty dictionaries and stable shelf indices; it is checked on both AArch32 and AArch64. Its runtime-facing API is generic over platform IDs and obtains pinyin through an injected provider.
The gesture adapter also compares `feed_into()`/`tick_into()` against the original allocating API across menu, power, volume/mute, fast-forward, rewind and Select/chord sequences, and checks that the reusable action buffer does not grow.
The timed-hold crate has seven tests for hidden tap feedback, progress timing, one-shot completion, release fade, disallowed cancellation, replacement/cancel, and backwards monotonic timestamps.

The `slot-model` core registry follows the Linkslot main 1.0.49 core metadata blob `cd877949a3b30c62cf178fd91add3e258a09c66d`, including armGBA netpacket metadata. The H700 machine model remains a target-specific six-entry compatibility table with the explicit `Platform::H700_VISIBLE` product allowlist; its `no_std`/`host-compat` changes in model/lib.rs, machine.rs and layout.rs are intentional. The upstream workspace declares GPL-3.0-or-later. Preserve that license and attribution in redistributed builds.


## LK event-step runtime (new persistent workspace member)

`slot-lk-runtime` is now included in this workspace and aligned to the Linkslot 1.0.49 validation baseline. The crate provides a cooperative, single-active-thread step:

1. Read one monotonic timestamp from the versioned C `H700TimeServiceV1`.
2. Drain at most the bounded H700 input batch and translate it through Linkslot's existing `Gestures` state machine.
3. Dispatch ordered actions to an application-owned `ActionHandler`.
4. Call the application tick once using the same monotonic timestamp.

Host regression covers dispatch ordering, menu-hold timer behavior, power edge sequencing and rejection of invalid service tables. The workspace CI now includes those tests and both freestanding targets. The runtime does not own an LK scheduler or heap, and it does not yet call the VFS v3 bridge, display/scanout, PCM, or emulator core; those services must be integrated behind explicit C-owned interfaces after their individual lifecycle and memory gates are approved.

`slot-lk-runtime` consumes only the versioned monotonic-time and input-service tables. Its test doubles are host-only. No device MMIO, hardware timer setup, GPIO scanning, framebuffer access, storage write or core execution is performed by this crate.


### Pinned Linkslot Session remapping boundary

The pinned 1.0.49 source overlay also patches the real `crates/slot/src/session.rs` input path: `Session::feed()` snapshots `App::platform()` once per raw-event batch and calls `Remap::feed_with_platform()`. That method scans `GameButton::of(platform)` rather than the 14-row cross-platform `CONFIGURED` table, so GB/GBC/GBA sessions cannot be captured by dormant SFC/MD X/Y rows. The generic `Remap::feed_with()` remains unchanged for legacy callers. Host regressions cover GBA and GBC and verify the generic legacy API still sees all rows. The actual overlay Remap now stores held physical/logical pairs in a fixed 14-slot array; its own Down/Up bookkeeping performs no heap growth. `Session::feed()` reuses a Session-owned 64-capacity action Vec and calls `Gestures::feed_into/tick_into`, avoiding temporary per-event Gesture Vecs; pressed/custom-shortcut tracking Vecs reserve 20 entries at Session construction. These are still growable std Vecs and other App std/IO/worker ownership remains, so this is not a full no_std or a formal all-input no-allocation claim.

This is the existing App-owned `Remap → Gestures → Action` pipeline. It is distinct from `slot-lk-runtime::H700EventLoop`, which is still a standalone no_std preintegration and is not wired to the full App Session. When adding a real H700 input source, route physical edges through exactly one pipeline; do not place the H700 remapper/gesture stage in front of Session and then run Session's own stages again. The PIO sampler still has no LK polling/InputSource bridge, so this overlay does not establish device input operation.

### Raw H700 InputSource → Linkslot Session bridge

The persistent `slot-input::InputSource` trait provides `poll_into()` while preserving the legacy `poll()` API. The isolated 1.0.49 overlay gives `Frontend` a 64-entry reusable raw-event Vec; `advance()` and `advance_at()` call `poll_into()` and drain raw edges straight into `Session::feed()`. `H700InputSource` overrides this path using its fixed 32-event stack batch and `extend_from_slice`, avoiding its compatibility `poll().to_vec()` allocation. The Linux `DeviceInput` host adapter also appends into caller storage and keeps its producer queue's Vec allocation.

This deliberately uses the existing single `Session::feed → Remap → Gestures → Action` path; the separate `H700GestureInput` / `H700EventLoop` pipeline is not inserted in front of the App. The source and Frontend overlay compile and are host-tested, but no LK startup code constructs the H700 source, and the PIO sampler is not scheduled to feed the C queue. Thus physical RG34XX input remains unverified and inactive until a real LK producer/lifecycle bridge is implemented.

### Physical RG34XX input source boundary

The 17-key active-FDT map, PA/PE snapshot-to-edge mapper and read-only PIO sampler are already present in `platform/h700/runtime/h700_rg34xx_input_map.c` and `h700_rg34xx_input_scan.c`. The injectable sampler interface exposes only `read32`; the direct implementation reads PA_DAT and PE_DAT once each. Host mocks verify offsets, edge order, invalid ABI rejection and physical X/Y mapping.

This does **not** connect PIO reads to the Linkslot runtime. The sampler is not called from `target_init()`, `apps_init()` or LK main; no LK polling scheduler/cadence or debounce policy is active, and no target-side LK execution has verified the read mapping. The active FDT marks the ADC keyboard disabled; PMIC Power remains a separate input source. Do not infer that the 17-key map is live in LK from host tests.

## Quick Menu application routing (new persistent workspace member)

`slot-app-router` extracts the exact input-to-command transition from upstream Linkslot 1.0.49 `App::quick_menu_input()` without copying the monolithic App or taking ownership of its side effects:

- Up/down use the existing `QuickRow::up/down` navigation table and return `CursorMoved`.
- Left/right return `ChangeSetting { row, right }`; the application owner still calls its existing setting mutation/persistence logic.
- A returns `OpenRow { row }`; the owner decides whether this is a nested page, utility/modal, or leaf action.
- B/MENU return `Parent { row }` when a parent exists, otherwise `Close`.
- All other actions return `Ignore`.

The router is called only while the application is in its Quick Menu phase. It intentionally does not globally intercept MENU: upstream Shelf uses MENU to open the Quick Menu, Playing uses it for the in-game utility menu, and overlays/search have their own handlers. Search-results navigation is now routed through typed commands; search keyboard cursor/IME state, pinyin composition, candidate generation and actual library hit selection remain owned by the full app.

The Quick Menu route has six host tests for entry row, cursor movement, left/right delegation, A delegation, parent/root exit, ignored actions and page-local navigation. SearchResults adds six tests for vertical wrap, seven-row page movement, viewport visibility, A/Insert, B/X/MENU and empty-list boundaries. No file, configuration, input device, display, audio or hardware side effect is performed.


### Search-results routing

`SearchResultsRouter` now matches upstream Linkslot 1.0.49 `App::search_results_input()`:

- `SEARCH_ROWS = 7`, matching the upstream viewport.
- Up/down wrap through the complete hit list; left/right jump by seven entries and clamp at the first/last hit.
- The selected index keeps the viewport offset visible using the same `keep_search_result_visible` rule as upstream.
- A/Insert emit `SelectHit { index }`; B emits `ReturnToKeyboard` so the app can restore the prior query; X/MENU emit `Close`.
- The router stores only hit count, selected index and viewport offset. Query, pinyin composition/candidates, SearchHit records and shelf/folder mapping remain app-owned.

The app-router now has **19 host tests**: six Quick Menu tests, six SearchResults tests and seven SearchKeyboard tests. It remains a typed routing extraction, not a connected full App adapter.


### Search keyboard and Pinyin candidate routing

`route_search_keyboard(action, snapshot)` now mirrors the pure input transition in upstream Linkslot 1.0.49 `App::game_search_input()` while preserving the existing UI/App state owners:

- Select enters candidate focus only if composition is nonempty and candidates are available; when focused, Select exits candidate focus.
- Up/Down while focused move candidate pages with wrap; Left/Right move the selected candidate with wrap; A commits the selected candidate; B leaves candidate focus.
- Without candidate focus, Up/Down/Left/Right return cursor-movement intents for the existing `slot_ui::keyboard::Cursor`; Y cycles its layout; A activates the existing cursor key; B backs up composition/text; Start confirms search; X/MENU closes.
- The snapshot carries only candidate focus/count/page/pages/selected and whether composition exists. It carries no query, strings, dictionary, rendered key geometry or SearchHit. The caller refreshes candidates and applies the typed command using the existing injected PinyinProvider and App helpers.

The keyboard router contributes seven tests for focus entry/exit, candidate page wrap, candidate selection wrap, empty/invalid candidate boundaries, cursor/key intents, and Backspace/Confirm/Close dispatch.


### Phase-aware App input dispatcher

`route_app_input(owner, action)` composes the pure routes without changing the upstream input-priority tree:

- `Shelf + QuickMenu` => `OpenQuickMenu`; `Shelf + X` => `OpenGameSearch`.
- `Playing + QuickMenu` => `OpenInGameMenu`, preserving the different in-game meaning.
- `QuickMenu`, `SearchResults` and `SearchKeyboard` owners dispatch to their respective typed routers.
- `Other` delegates the action back to the existing App handler.

The pure dispatcher expects App to resolve its owner and modal priority. The isolated source overlay now wires it into the actual Linkslot 1.0.49 App::apply() at priority-safe points: power/upgrade/intro/sync and search/keyboard/popup/utility/game-menu handlers remain first; Shelf CorePicker remains a hard gate. The adapter maps typed commands back to existing App methods and preserves App ownership of query, Pinyin state, SearchHit, settings and side effects. This patch is applied only to the snapshot-pinned CI checkout; upstream/linkslot remains immutable. The integration static guard and complete Frontend build passed in runtime-slices #45745328247 and full feasibility #45746788491.

Four tests cover Shelf-vs-Playing MENU, Shelf search open, active QuickMenu row dispatch, SearchResults/Keyboard ownership and delegation to other overlays. The app-router has **23 tests** across its three pure routers and phase-aware dispatcher. The source overlay is guarded by scripts/test-linkslot-app-router-integration.py.


The C-owned H700 read-only VFS provider is host-tested for 16 independent file handles and 8 directory handles, including exhaustion and stale-handle rejection. The static-core lifecycle test installs a complete fake VFS backend before opening built-in mGBA and asserts that mGBA successfully negotiates VFS v3 from retro_init(). Neither test is device-side execution; ROM/save writes remain disabled.


### H700 runtime service bootstrap

H700RuntimeServicesV2 (aggregate ABI v2; nested time, input, newlib and VFS descriptors each carry their own v1 version) groups the C-owned monotonic-time, input-drain, newlib-install and VFS-install service tables. H700RuntimeSession::bootstrap() validates descriptor versions/sizes and callback presence, constructs the bounded event loop, installs newlib and VFS, and only then calls the supplied static-core opener. `bootstrap_with_controls()` additionally accepts the resolved per-game controls map and shoulder layout. The generic session owns a core RAII handle; an open error leaves the process-lifetime VFS backend installed, so the VFS installer must be idempotent. The heap must already be initialized and qualified before bootstrap. Five new lifecycle/error tests plus the workspace tests passed; C _Static_assert probes validate aggregate descriptor offsets/sizes on AArch32 and AArch64. Runtime-slices #45748496564 and full feasibility #45748496582 succeeded. A read-only RG34XX PIO input sampler and 17-key snapshot-to-edge mapper exist under `platform/h700/runtime/` with mock/host tests. The single-shot sampler reads only PA_DAT/PE_DAT and is not called from `target_init()`, `apps_init()` or LK main. A separate optional caller-timed, fixed-memory debounce model exists and is host-tested, but no production threshold is selected and no LK timer cadence, sampler scheduling, heap provider or live main-loop/core binding is active; this is not a device runtime.
