#!/usr/bin/env python3
"""Apply persistent H700 no_std Linkslot business/state crates to a temp source tree."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path

SNAPSHOT_PIN_FILE = Path(__file__).resolve().parents[1] / "integration/linkslot/upstream-snapshot.sha"
PINNED_SNAPSHOT = SNAPSHOT_PIN_FILE.read_text(encoding="ascii").strip()
UPSTREAM_CRATES = ("slot-input", "slot-model", "slot-i18n")


def run_git(source: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(source), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return result.stdout.strip()


def replace_upstream_package(source_crate: Path, destination: Path) -> None:
    manifest = source_crate / "Cargo.toml"
    src = source_crate / "src"
    if not manifest.is_file() or not src.is_dir() or not destination.is_dir():
        raise RuntimeError(f"incomplete upstream/persistent crate: {source_crate}")
    old_src = destination / "src"
    if old_src.exists():
        shutil.rmtree(old_src)
    shutil.copytree(src, old_src)
    shutil.copy2(manifest, destination / "Cargo.toml")


def add_new_package(source_crate: Path, destination: Path) -> None:
    manifest = source_crate / "Cargo.toml"
    src = source_crate / "src"
    if not manifest.is_file() or not src.is_dir():
        raise RuntimeError(f"incomplete persistent crate: {source_crate}")
    if destination.exists():
        raise RuntimeError(f"new package destination already exists: {destination}")
    destination.mkdir(parents=True)
    shutil.copytree(src, destination / "src")
    shutil.copy2(manifest, destination / "Cargo.toml")


def patch_frontend(source: Path) -> None:
    slot_manifest = source / "crates/slot/Cargo.toml"
    manifest_text = slot_manifest.read_text(encoding="utf-8")
    dependency = 'slot-frontend-state = { path = "../slot-frontend-state" }'
    picker_dependency = 'slot-core-picker = { path = "../slot-core-picker" }'
    link_state_dependency = 'slot-link-state = { path = "../slot-link-state" }'
    link_kind_dependency = 'slot-link-kind = { path = "../slot-link-kind" }'
    video_mode_dependency = 'slot-video-mode = { path = "../slot-video-mode" }'
    rom_id_dependency = 'slot-rom-id = { path = "../slot-rom-id" }'
    game_search_dependency = 'slot-game-search = { path = "../slot-game-search" }'
    hold_state_dependency = 'slot-hold-state = { path = "../slot-hold-state" }'
    changed_manifest = False
    if dependency not in manifest_text:
        anchor = 'slot-model = { path = "../slot-model" }\n'
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-model dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + dependency + "\n")
        changed_manifest = True
    if picker_dependency not in manifest_text:
        anchor = dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-frontend-state dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + picker_dependency + "\n")
        changed_manifest = True
    if link_state_dependency not in manifest_text:
        anchor = picker_dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-core-picker dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + link_state_dependency + "\n")
        changed_manifest = True
    if link_kind_dependency not in manifest_text:
        anchor = link_state_dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-link-state dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + link_kind_dependency + "\n")
        changed_manifest = True
    if video_mode_dependency not in manifest_text:
        anchor = link_kind_dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-link-kind dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + video_mode_dependency + "\n")
        changed_manifest = True
    if rom_id_dependency not in manifest_text:
        anchor = video_mode_dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-video-mode dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + rom_id_dependency + "\n")
        changed_manifest = True
    if game_search_dependency not in manifest_text:
        anchor = rom_id_dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-rom-id dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + game_search_dependency + "\n")
        changed_manifest = True
    if hold_state_dependency not in manifest_text:
        anchor = game_search_dependency + "\n"
        if manifest_text.count(anchor) != 1:
            raise RuntimeError("cannot locate slot-game-search dependency in slot/Cargo.toml")
        manifest_text = manifest_text.replace(anchor, anchor + hold_state_dependency + "\n")
        changed_manifest = True
    if changed_manifest:
        slot_manifest.write_text(manifest_text, encoding="utf-8")

    # QuickRow is a pure row/page model; rendering and QuickValue faces stay in slot-ui.
    quick_ui_manifest = source / "crates/slot-ui/Cargo.toml"
    quick_ui_cargo = quick_ui_manifest.read_text(encoding="utf-8")
    quick_ui_anchor = 'slot-model = { path = "../slot-model" }' + chr(10)
    quick_ui_dependency = 'slot-quick-menu = { path = "../slot-quick-menu" }' + chr(10)
    if quick_ui_dependency not in quick_ui_cargo:
        if quick_ui_cargo.count(quick_ui_anchor) != 1:
            raise RuntimeError("cannot locate slot-model dependency in slot-ui/Cargo.toml")
        quick_ui_manifest.write_text(
            quick_ui_cargo.replace(quick_ui_anchor, quick_ui_anchor + quick_ui_dependency),
            encoding="utf-8",
        )

    quick_menu_path = source / "crates/slot-ui/src/quick_menu.rs"
    quick_menu_text = quick_menu_path.read_text(encoding="utf-8")
    row_start = "#[derive(Copy, Clone, PartialEq, Eq, Debug)]" + chr(10) + "pub enum QuickRow {" + chr(10)
    value_start = "#[derive(Copy, Clone, PartialEq, Eq, Debug)]" + chr(10) + "pub enum QuickValue {" + chr(10)
    if quick_menu_text.count(row_start) != 1 or quick_menu_text.count(value_start) != 1:
        raise RuntimeError("Linkslot QuickRow/QuickValue extraction anchors changed")
    if "pub use slot_quick_menu::{QuickRow, ResumeAction};" in quick_menu_text:
        raise RuntimeError("QuickRow no_std re-export already appears in quick_menu.rs")
    row_at = quick_menu_text.index(row_start)
    value_at = quick_menu_text.index(value_start, row_at)
    # The icon/badge adapter belongs to the 1.1.15 shape, where the renderer
    # calls QuickRow::menu_icon(); 1.0.49 renders through slot-ui's own module
    # and has no MenuIcon/Badge here, so injecting it would not compile.
    needs_icon_adapter = "row.menu_icon(), row.menu_badge()" in quick_menu_text
    adapter = ""
    if needs_icon_adapter:
        adapter = (
            "// Rendering lives in slot-ui, so the icon/badge mapping must too:" + chr(10)
            + "// Rust does not allow inherent methods on a re-exported foreign type." + chr(10)
            + "pub(crate) fn row_menu_icon(row: QuickRow) -> MenuIcon {" + chr(10)
            + "    match row {" + chr(10)
            + "        // Performance reads as a dial rather than a settings gear." + chr(10)
            + "        QuickRow::CpuPerformance => MenuIcon::Gauge," + chr(10)
            + "        _ => MenuIcon::Gear," + chr(10)
            + "    }" + chr(10)
            + "}" + chr(10)
            + chr(10)
            + "pub(crate) fn row_menu_badge(_row: QuickRow) -> Badge {" + chr(10)
            + "    Badge::None" + chr(10)
            + "}" + chr(10) + chr(10)
        )
    quick_menu_text = (
        quick_menu_text[:row_at]
        + "pub use slot_quick_menu::{QuickRow, ResumeAction};" + chr(10) + chr(10)
        + adapter
        + quick_menu_text[value_at:]
    )
    host_import = "use slot_store::{Platform, ResumeKind};" + chr(10)
    if quick_menu_text.count(host_import) != 1:
        raise RuntimeError("QuickRow host-only Platform/ResumeKind import changed")
    quick_menu_text = quick_menu_text.replace(host_import, "")

    # Keep the CPU row visible but strictly unavailable until H700 runtime
    # initialization has an approved board profile and real telemetry.
    value_enum_anchor = "    LanguageEn,\n}\n\nimpl QuickValue {"
    value_enum_new = (
        "    LanguageEn,\n"
        "    /// H700 policy service is not initialized/approved on this target.\n"
        "    CpuPerformanceUnavailable,\n"
        "}\n\nimpl QuickValue {"
    )
    if quick_menu_text.count(value_enum_anchor) != 1:
        raise RuntimeError("QuickValue enum append anchor changed")
    quick_menu_text = quick_menu_text.replace(value_enum_anchor, value_enum_new)

    value_all_anchor = "        QuickValue::LanguageEn,\n    ];"
    value_all_new = "        QuickValue::LanguageEn,\n        QuickValue::CpuPerformanceUnavailable,\n    ];"
    if quick_menu_text.count(value_all_anchor) != 1:
        raise RuntimeError("QuickValue::ALL append anchor changed")
    quick_menu_text = quick_menu_text.replace(value_all_anchor, value_all_new)
    # Bump whatever the snapshot declares, not a hard-coded 37: 1.1.15 already
    # grew the array, and a fixed replacement leaves 41 values behind "40".
    length_match = re.search(r"pub const ALL: \[QuickValue; (\d+)\]", quick_menu_text)
    if length_match is None:
        raise RuntimeError("QuickValue::ALL declaration not found")
    quick_menu_text = (
        quick_menu_text[:length_match.start(1)]
        + str(int(length_match.group(1)) + 1)
        + quick_menu_text[length_match.end(1):]
    )

    value_text_anchor = (
        '            QuickValue::LanguageEn => slot_i18n::t(lang, "device.quick.value.language_en"),\n'
    )
    value_text_new = value_text_anchor + (
        '            QuickValue::CpuPerformanceUnavailable => match lang {\n'
        '                Language::ZhCn => "暂不可用",\n'
        '                Language::EnUs => "Unavailable",\n'
        '            },\n'
    )
    if quick_menu_text.count(value_text_anchor) != 1:
        raise RuntimeError("QuickValue::text language append anchor changed")
    quick_menu_text = quick_menu_text.replace(value_text_anchor, value_text_new)
    # 1.1.15 renders icons through inherent methods on QuickRow; the type is a
    # re-export now, so the call site has to use the free functions instead.
    call_anchor = "row.menu_icon(), row.menu_badge()"
    if call_anchor in quick_menu_text:
        quick_menu_text = quick_menu_text.replace(
            call_anchor, "row_menu_icon(row), row_menu_badge(row)")

    # The enum has no gauge glyph upstream; the performance row needs one.
    # Anchor on the enum block rather than on a particular last variant.
    enum_match = re.search(r"pub\(crate\) enum MenuIcon \{([\s\S]*?)\n\}", quick_menu_text)
    if needs_icon_adapter and enum_match is not None and "Gauge," not in enum_match.group(1):
        quick_menu_text = (
            quick_menu_text[:enum_match.start(1)]
            + enum_match.group(1)
            + chr(10) + "    /// Performance dial."
            + chr(10) + "    Gauge,"
            + quick_menu_text[enum_match.end(1):]
        )

    menu_icon_path = source / "crates/slot-ui/src/menu_icon.rs"
    if menu_icon_path.is_file():
        icon_text = menu_icon_path.read_text(encoding="utf-8")
        draw_anchor = "        MenuIcon::Update => {"
        if "MenuIcon::Gauge =>" not in icon_text and draw_anchor in icon_text:
            icon_text = icon_text.replace(
                draw_anchor,
                "        MenuIcon::Gauge => {" + chr(10)
                + "            // Performance: a dial arc with a needle." + chr(10)
                + "            c.arc(17.0, 17.0, 12.0, 135.0, 405.0, w);" + chr(10)
                + "            c.line((17.0, 17.0), (22.5, 12.0), w);" + chr(10)
                + "            c.disc(17.0, 17.0, 1.6);" + chr(10)
                + "        }" + chr(10) + draw_anchor,
                1,
            )
            menu_icon_path.write_text(icon_text, encoding="utf-8")
    quick_menu_path.write_text(quick_menu_text, encoding="utf-8")

    slot_ui_lib_path = source / "crates/slot-ui/src/lib.rs"
    slot_ui_lib = slot_ui_lib_path.read_text(encoding="utf-8")
    # 1.1.15 wraps the list between QuickValue and QUICK_CARD_H, so anchor on the
    # shorter run that both snapshots contain.
    export_anchor = "QuickMenuFaces, QuickRow, QuickValue,"
    export_new = "QuickMenuFaces, QuickRow, QuickValue, ResumeAction,"
    if slot_ui_lib.count(export_anchor) != 1:
        raise RuntimeError("slot-ui QuickMenu re-export block changed")
    slot_ui_lib_path.write_text(slot_ui_lib.replace(export_anchor, export_new), encoding="utf-8")

    frontend_path = source / "crates/slot/src/frontend.rs"
    frontend = frontend_path.read_text(encoding="utf-8")
    start_marker = "/// Which language the baked [`UiFaces`] belong to, and which build is in\n"
    end_marker = "pub struct Frontend {\n"
    if frontend.count(start_marker) != 1 or frontend.count(end_marker) != 1:
        raise RuntimeError("Linkslot FacesLang source block does not match the pinned snapshot")
    start = frontend.index(start_marker)
    end = frontend.index(end_marker, start)
    if "pub struct FacesLang" not in frontend[start:end] or "impl FacesLang" not in frontend[start:end]:
        raise RuntimeError("FacesLang declaration/implementation was not found in expected block")
    frontend = frontend[:start] + frontend[end:]

    import_anchor = "use crate::wallpaper;\n"
    imported = "use slot_frontend_state::FacesLang;\n"
    if frontend.count(import_anchor) != 1:
        raise RuntimeError("cannot locate Linkslot frontend import insertion point")
    if imported not in frontend:
        frontend = frontend.replace(import_anchor, import_anchor + imported)

    field_anchor = "    faces_lang: FacesLang,\n"
    field_replacement = "    faces_lang: FacesLang<Language>,\n"
    if frontend.count(field_anchor) != 1:
        raise RuntimeError("cannot locate Frontend FacesLang field")
    frontend = frontend.replace(field_anchor, field_replacement)
    if "pub struct FacesLang" in frontend:
        raise RuntimeError("local FacesLang implementation was not fully removed")
    frontend_path.write_text(frontend, encoding="utf-8")

    app_path = source / "crates/slot/src/app.rs"
    app = app_path.read_text(encoding="utf-8")
    hold_import = "pub use slot_hold_state::{HoldPrompt as FolderHold, TimedHold};" + chr(10)
    app_import_anchor = "use crate::audio::Sfx;\n"
    if app_import_anchor not in app:
        raise RuntimeError("cannot locate App import insertion point")
    if hold_import not in app:
        app = app.replace(app_import_anchor, app_import_anchor + hold_import)

    quick_row_import_anchor = "QuickMenu, QuickMenuFaces, QuickRow, QuickValue, Refusal"
    quick_row_import_new = "QuickMenu, QuickMenuFaces, QuickRow, QuickValue, ResumeAction, Refusal"
    if app.count(quick_row_import_anchor) != 1:
        raise RuntimeError("App QuickRow import anchor changed")
    app = app.replace(quick_row_import_anchor, quick_row_import_new)

    app_replacements = (
        ("core_picker: Option<CorePicker>,", "core_picker: Option<CorePicker<Core>>,"),
        ("pub fn core_picker_chip(&self) -> Option<Chip> {",
         "pub fn core_picker_chip(&self) -> Option<Chip<Core>> {"),
        ("pub fn core_picker_layout(&self) -> Option<ThreeLayout> {",
         "pub fn core_picker_layout(&self) -> Option<ThreeLayout<Core>> {"),
        ("fn core_picker_shown(&self) -> Option<&CorePicker> {",
         "fn core_picker_shown(&self) -> Option<&CorePicker<Core>> {"),
        ("fn draw_core_picker(&self, picker: &CorePicker, out: &mut Vec<Draw>) {",
         "fn draw_core_picker(&self, picker: &CorePicker<Core>, out: &mut Vec<Draw>) {"),
    )
    for old, new in app_replacements:
        if app.count(old) != 1:
            raise RuntimeError(f"expected exactly one App core-picker type: {old}")
        app = app.replace(old, new)

    hold_type_start = app.find("#[derive(Clone, Copy, Debug, PartialEq)]\npub struct FolderHold {")
    hold_type_end = app.find("\n}\n", hold_type_start)
    if hold_type_start < 0 or hold_type_end < 0:
        raise RuntimeError("original FolderHold type markers not found in pinned Linkslot source")
    app = app[:hold_type_start] + app[hold_type_end + 3:]

    field_old = "    folder_hold_since: Option<Millis>,\n    folder_hold_fade: Option<(Millis, f32)>,\n"
    field_new = "    folder_hold: TimedHold,\n"
    if app.count(field_old) != 1:
        raise RuntimeError("App folder hold fields do not match pinned source")
    app = app.replace(field_old, field_new)

    init_old = "            folder_hold_since: None,\n            folder_hold_fade: None,\n"
    init_new = "            folder_hold: TimedHold::new(FOLDER_HINT_DELAY_MS, FOLDER_HOLD_MS, FOLDER_HOLD_FADE_MS),\n"
    if app.count(init_old) != 1:
        raise RuntimeError("App folder hold initializer does not match pinned source")
    app = app.replace(init_old, init_new)

    prompt_old = """    pub fn folder_hold_prompt(&self) -> Option<FolderHold> {
        let now = self.now();
        if let Some(since) = self.folder_hold_since {
            let elapsed = now.saturating_sub(since);
            if elapsed < FOLDER_HINT_DELAY_MS {
                return None;
            }
            let span = FOLDER_HOLD_MS - FOLDER_HINT_DELAY_MS;
            let progress = ((elapsed - FOLDER_HINT_DELAY_MS) as f32 / span as f32).clamp(0.0, 1.0);
            return Some(FolderHold {
                progress,
                alpha: 1.0,
            });
        }
        let (at, progress) = self.folder_hold_fade?;
        let gone = now.saturating_sub(at) as f32 / FOLDER_HOLD_FADE_MS as f32;
        (gone < 1.0).then_some(FolderHold {
            progress,
            alpha: 1.0 - gone,
        })
    }
"""
    prompt_new = """    pub fn folder_hold_prompt(&self) -> Option<FolderHold> {
        self.folder_hold.prompt(self.now())
    }
"""
    if app.count(prompt_old) != 1:
        raise RuntimeError("folder_hold_prompt implementation does not match pinned source")
    app = app.replace(prompt_old, prompt_new)

    cancel_old = """    fn cancel_folder_hold(&mut self) {
        self.folder_hold_since = None;
        self.folder_hold_fade = None;
    }
"""
    cancel_new = """    fn cancel_folder_hold(&mut self) {
        self.folder_hold.cancel();
    }
"""
    if app.count(cancel_old) != 1:
        raise RuntimeError("cancel_folder_hold implementation does not match pinned source")
    app = app.replace(cancel_old, cancel_new)

    release_old = """    fn release_folder_hold(&mut self) {
        let now = self.now();
        if let Some(since) = self.folder_hold_since.take() {
            let elapsed = now.saturating_sub(since);
            if elapsed >= FOLDER_HINT_DELAY_MS && elapsed < FOLDER_HOLD_MS {
                let span = FOLDER_HOLD_MS - FOLDER_HINT_DELAY_MS;
                let progress = (elapsed - FOLDER_HINT_DELAY_MS) as f32 / span as f32;
                self.folder_hold_fade = Some((now, progress.clamp(0.0, 1.0)));
            }
        }
    }
"""
    release_new = """    fn release_folder_hold(&mut self) {
        self.folder_hold.release(self.now());
    }
"""
    if app.count(release_old) != 1:
        raise RuntimeError("release_folder_hold implementation does not match pinned source")
    app = app.replace(release_old, release_new)

    tick_old = """    fn tick_folder_hold(&mut self, now: Millis) {
        if let Some((at, _)) = self.folder_hold_fade {
            if now.saturating_sub(at) >= FOLDER_HOLD_FADE_MS {
                self.folder_hold_fade = None;
            }
        }
        let Some(since) = self.folder_hold_since else {
            return;
        };
        if !self.folder_hold_allowed() {
            self.cancel_folder_hold();
            return;
        }
        if now.saturating_sub(since) < FOLDER_HOLD_MS {
            return;
        }
        self.folder_hold_since = None;
        self.folder_hold_fade = None;
        self.toggle_folder_mode();
    }
"""
    tick_new = """    fn tick_folder_hold(&mut self, now: Millis) {
        let allowed = self.folder_hold_allowed();
        if self.folder_hold.tick(now, allowed) {
            self.toggle_folder_mode();
        }
    }
"""
    if app.count(tick_old) != 1:
        raise RuntimeError("tick_folder_hold implementation does not match pinned source")
    app = app.replace(tick_old, tick_new)

    app = app.replace(
        "                self.folder_hold_since = Some(self.now());\n                self.folder_hold_fade = None;\n",
        "                self.folder_hold.begin(self.now());\n",
    )
    app = app.replace(
        "        self.folder_hold_since = None;\n        self.folder_hold_fade = None;\n",
        "        self.folder_hold.cancel();\n",
    )
    app = app.replace("        self.folder_hold_fade = None;\n", "        self.folder_hold.cancel();\n")
    app = app.replace("self.folder_hold_since.is_some()", "self.folder_hold.is_active()")
    if "folder_hold_since" in app or "folder_hold_fade" in app:
        raise RuntimeError("unconverted folder hold fields remain in App")

    open_three_old = "CorePicker::open_three(seat, options, alt, now)"
    open_three_new = """{
                let slot2 = if seat == Core::Mgba {
                    alt.filter(|core| *core != Core::Mgba).unwrap_or(Core::Gpsp)
                } else {
                    seat
                };
                let layout = if options.contains(&Core::Mgba)
                    && options.contains(&Core::Gpsp)
                    && options.contains(&Core::Armgba)
                {
                    let tray = if slot2 == Core::Gpsp {
                        Core::Armgba
                    } else {
                        Core::Gpsp
                    };
                    Some(ThreeLayout::new(Core::Mgba, slot2, tray))
                } else {
                    None
                };
                match layout {
                    Some(layout) => CorePicker::open_three(seat, options, layout, now),
                    None => CorePicker::open(seat, options, now),
                }
            }"""
    if app.count(open_three_old) != 1:
        raise RuntimeError("Linkslot 1.0.49 three-core constructor call does not match source")
    app = app.replace(open_three_old, open_three_new)

    default_resume_old = """            QuickRow::DefaultLoad | QuickRow::DefaultSave => row
                .resume_default()
                .map(|kind| QuickValue::flag(self.state.resume_default(kind))),
"""
    default_resume_new = """            QuickRow::DefaultLoad | QuickRow::DefaultSave => row
                .resume_default()
                .map(|action| {
                    let kind = match action {
                        ResumeAction::Load => ResumeKind::Load,
                        ResumeAction::Save => ResumeKind::Save,
                    };
                    QuickValue::flag(self.state.resume_default(kind))
                }),
"""
    if app.count(default_resume_old) != 1:
        raise RuntimeError("App default resume QuickRow adapter anchor changed")
    app = app.replace(default_resume_old, default_resume_new)

    resume_old = """            | QuickRow::SaveGbc => row.resume().map(|(platform, kind)| {
                match self.state.resume_override(platform, kind) {
"""
    resume_new = """            | QuickRow::SaveGbc => row.resume().map(|(platform, action)| {
                let kind = match action {
                    ResumeAction::Load => ResumeKind::Load,
                    ResumeAction::Save => ResumeKind::Save,
                };
                match self.state.resume_override(platform, kind) {
"""
    if app.count(resume_old) != 1:
        raise RuntimeError("App per-platform resume QuickRow adapter anchor changed")
    app = app.replace(resume_old, resume_new)

    cpu_value_old = """            QuickRow::Language => Some(match self.language {
                Language::ZhCn => QuickValue::LanguageZh,
                Language::EnUs => QuickValue::LanguageEn,
            }),
            QuickRow::ButtonLayout => None,
"""
    cpu_value_new = """            QuickRow::Language => Some(match self.language {
                Language::ZhCn => QuickValue::LanguageZh,
                Language::EnUs => QuickValue::LanguageEn,
            }),
            QuickRow::CpuPerformance => Some(QuickValue::CpuPerformanceUnavailable),
            QuickRow::ButtonLayout => None,
"""
    if app.count(cpu_value_old) != 1:
        raise RuntimeError("App CPU Performance quick_value anchor changed")
    app = app.replace(cpu_value_old, cpu_value_new)

    cpu_change_old = "        if row == QuickRow::Language {\n"
    cpu_change_new = (
        "        if row == QuickRow::CpuPerformance {\n"
        "            // No approved H700 runtime/profile: this row is display-only.\n"
        "            // Do not persist a request or imply that hardware changed.\n"
        "            return;\n"
        "        }\n"
        "        if row == QuickRow::Language {\n"
    )
    if app.count(cpu_change_old) != 1:
        raise RuntimeError("App CPU Performance change guard anchor changed")
    app = app.replace(cpu_change_old, cpu_change_new)

    cpu_match_old = "            | QuickRow::Language => return,\n"
    cpu_match_new = "            | QuickRow::CpuPerformance\n            | QuickRow::Language => return,\n"
    if app.count(cpu_match_old) != 1:
        raise RuntimeError("App CPU Performance exhaustive match anchor changed")
    app = app.replace(cpu_match_old, cpu_match_new)

    open_row_old = (
        "            | QuickRow::LidTimeout" + chr(10)
        + "            | QuickRow::Language" + chr(10)
        + "            | QuickRow::Rewind" + chr(10)
    )
    open_row_new = (
        "            | QuickRow::LidTimeout" + chr(10)
        + "            | QuickRow::Language" + chr(10)
        + "            | QuickRow::CpuPerformance" + chr(10)
        + "            | QuickRow::Rewind" + chr(10)
    )
    if app.count(open_row_old) != 1:
        raise RuntimeError("App open_quick_row CPU no-op anchor changed")
    app = app.replace(open_row_old, open_row_new)

    cpu_quick_row_tests = r"""
#[cfg(test)]
mod h700_cpu_performance_quick_row_tests {
    use super::*;

    #[test]
    fn cpu_performance_row_is_visible_but_explicitly_unavailable() {
        let mut app = App::new(Vec::new());
        assert_eq!(
            QuickValue::ALL.len(),
            38,
            "CPU unavailable value must append without shifting previous values"
        );
        assert_eq!(QuickValue::CpuPerformanceUnavailable.index(), 37);
        assert_eq!(
            app.quick_value(QuickRow::CpuPerformance),
            Some(QuickValue::CpuPerformanceUnavailable)
        );
        assert!(!QuickRow::CpuPerformance.opens());
        app.change_setting(QuickRow::CpuPerformance, true);
        app.change_setting(QuickRow::CpuPerformance, false);
        assert_eq!(
            app.quick_value(QuickRow::CpuPerformance),
            Some(QuickValue::CpuPerformanceUnavailable)
        );
    }

    #[test]
    fn unavailable_cpu_performance_request_does_not_write_to_storage() {
        let dir = tempfile::tempdir().unwrap();
        let mut app = App::new(Vec::new());
        app.root = Some(dir.path().to_path_buf());

        app.change_setting(QuickRow::CpuPerformance, true);
        app.change_setting(QuickRow::CpuPerformance, false);

        assert_eq!(
            std::fs::read_dir(dir.path()).unwrap().count(),
            0,
            "an unavailable performance request must not create or persist settings"
        );
    }
}
"""
    if "mod h700_cpu_performance_quick_row_tests" in app:
        raise RuntimeError("CPU QuickRow regression tests already injected")
    app += chr(10) + cpu_quick_row_tests

    app_path.write_text(app, encoding="utf-8")



def patch_session_power_led(source: Path) -> None:
    """Tie the RG34XX PI12 work LED to Linkslot's actual game session."""
    path = source / "crates/slot/src/session.rs"
    text = path.read_text(encoding="utf-8")

    import_anchor = "use crate::prefetch::Prefetch;\n"
    if text.count(import_anchor) != 1:
        raise RuntimeError("unexpected Linkslot Session imports")
    rust_ffi = """
#[cfg(target_os = "none")]
extern "C" {
    fn h700_rg34xx_power_led_set_game_active(active: u32) -> i32;
}

fn set_h700_power_led_game_active(active: bool) -> i32 {
    #[cfg(target_os = "none")]
    {
        // The C service retries initialization when the early target hook
        // could not access PIO yet.
        unsafe { h700_rg34xx_power_led_set_game_active(u32::from(active)) }
    }
    #[cfg(not(target_os = "none"))]
    {
        let _ = active;
        0
    }
}
"""
    text = text.replace(import_anchor, import_anchor + rust_ffi, 1)

    field_anchor = "    driven: bool,\n"
    if text.count(field_anchor) != 1:
        raise RuntimeError("unexpected Linkslot Session fields")
    text = text.replace(
        field_anchor,
        field_anchor + "    power_led: slot_frontend_state::GamePowerLedState,\n",
        1,
    )

    init_anchor = "            driven: false,\n"
    if text.count(init_anchor) != 1:
        raise RuntimeError("unexpected Linkslot Session initializer")
    text = text.replace(
        init_anchor,
        init_anchor + "            power_led: slot_frontend_state::GamePowerLedState::default(),\n",
        1,
    )

    # 1.0.49 ends feed with sync_pad() directly; 1.1.15 keeps two more lines
    # (a clock read and a prefetch) and its next function is sync_rumble. Both
    # shapes place sync_pad() as the last input-side call, so the hook goes
    # immediately before it either way.
    feed_anchor = "        self.sync_pad();\n    }\n\n    fn sync_pad(&mut self) {"
    feed_anchor_1115 = (
        "        self.sync_pad();\n"
        "        let now = self.app.now();\n"
        "        self.prefetch.browse(self.app.browsed_rom(), now);\n"
        "    }\n"
    )
    if text.count(feed_anchor) == 1:
        text = text.replace(
            feed_anchor,
            "        self.sync_power_led();\n" + feed_anchor,
            1,
        )
    elif text.count(feed_anchor_1115) == 1:
        text = text.replace(
            feed_anchor_1115,
            "        self.sync_power_led();\n" + feed_anchor_1115,
            1,
        )
    else:
        index = text.find("self.sync_pad();")
        excerpt = text[index:index + 160] if index >= 0 else "<no sync_pad call>"
        raise RuntimeError(
            "unexpected Linkslot input-feed tail; near:\n" + excerpt
        )

    update_anchor = "    pub fn update(&mut self, dt: f32) {\n        self.bridge_link(|app| app.update(dt));\n"
    if text.count(update_anchor) != 1:
        raise RuntimeError("unexpected Linkslot Session update entry")
    method = """    /// Keep the work LED aligned with game lifecycle transitions. The
    /// no_std state suppresses repeat requests, so MMIO is called only once
    /// on each transition rather than on every rendered frame.
    fn sync_power_led(&mut self) {
        let active = matches!(
            self.app.phase(),
            Phase::Playing { .. } | Phase::Polaroids { .. }
        );
        if let Some(active) = self.power_led.request_game_active(active) {
            let result = set_h700_power_led_game_active(active);
            if result != 0 {
                eprintln!("slot: RG34XX power LED transition failed: {result}");
            }
        }
    }

"""
    text = text.replace(update_anchor, method + update_anchor, 1)
    text = text.replace(
        update_anchor,
        update_anchor + "        self.sync_power_led();\n",
        1,
    )

    path.write_text(text, encoding="utf-8")

def patch_h700_platform_visibility(source: Path) -> None:
    """Make the isolated H700 Linkslot App expose and scan only GB/GBC/GBA."""
    scan_path = source / "crates/slot-store/src/scan.rs"
    scan = scan_path.read_text(encoding="utf-8")
    scan_count = scan.count("Platform::ALL")
    if scan_count == 4:
        scan = scan.replace("Platform::ALL", "Platform::H700_VISIBLE")
    else:
        # 1.1.15 moved enumeration behind platform_packs::available_platforms,
        # which builds the list from Platform::BUILTIN plus activated packs.
        # Filter the assembled list so the product only sees GBA/GB/GBC.
        # The enumeration itself lives in platform_packs::available_platforms.
        packs_path = source / "crates/slot-store/src/platform_packs.rs"
        if not packs_path.is_file():
            raise RuntimeError("Linkslot platform pack module is missing")
        packs = packs_path.read_text(encoding="utf-8")
        enum_anchor = "    out.extend(active_platforms(root));\n    out\n"
        if packs.count(enum_anchor) != 1:
            raise RuntimeError(
                "Linkslot platform enumeration changed: "
                f"{scan_count} Platform::ALL references and no known BUILTIN list"
            )
        packs = packs.replace(
            enum_anchor,
            "    out.extend(active_platforms(root));\n"
            "    out.retain(|platform| Platform::H700_VISIBLE.contains(platform));\n"
            "    out\n",
            1,
        )
        packs_path.write_text(packs, encoding="utf-8")
    scan_tests = r"""

#[cfg(test)]
mod h700_scan_visibility_tests {
    use super::*;

    #[test]
    fn scan_quiet_ignores_non_product_platform_directories() {
        let root = tempfile::tempdir().unwrap();
        for (directory, filename) in [
            ("GBA", "Gba.gba"),
            ("GB", "Gb.gb"),
            ("GBC", "Gbc.gbc"),
            ("FC", "Other.nes"),
            ("SFC", "Other.sfc"),
            ("MD", "Other.md"),
        ] {
            let games = root.path().join("Games").join(directory);
            std::fs::create_dir_all(&games).unwrap();
            std::fs::write(games.join(filename), b"rom").unwrap();
        }

        let carts = scan_quiet(root.path()).unwrap();
        let visible: Vec<Platform> = carts.into_iter().map(|cart| cart.platform).collect();
        assert_eq!(visible, Platform::H700_VISIBLE.to_vec());
    }
}
"""
    if "mod h700_scan_visibility_tests" in scan:
        raise RuntimeError("H700 scanner visibility tests already exist")
    scan += chr(10) + scan_tests
    if "Platform::ALL" in scan:
        raise RuntimeError("unfiltered Platform::ALL remains in the H700 ROM scanner")
    scan_path.write_text(scan, encoding="utf-8")

    app_path = source / "crates/slot/src/app.rs"
    app = app_path.read_text(encoding="utf-8")
    app_count = app.count("Platform::ALL")
    if app_count == 3:
        app = app.replace("Platform::ALL", "Platform::H700_VISIBLE")
    elif app_count in (5, 6):
        # 1.1.15 adds one documentation mention and keeps four code sites.
        # Replace the code sites only; the comment must keep naming Platform::ALL.
        app = "\n".join(
            line if line.lstrip().startswith("///")
            else line.replace("Platform::ALL", "Platform::H700_VISIBLE")
            for line in app.split("\n")
        )
    else:
        raise RuntimeError(
            "Linkslot App platform enumeration changed: "
            f"expected 3 (1.0.49), 5 (1.1.15) or 6 (1.1.15 + BUILTIN) Platform::ALL references, found {app_count}"
        )
    app_tests = r"""

#[cfg(test)]
mod h700_product_platform_visibility_tests {
    use super::*;

    #[test]
    fn shelf_rows_only_include_gba_gb_gbc() {
        let rows = shelves_of(Vec::new(), &SlotState::default());
        let visible: Vec<Platform> = rows
            .iter()
            .filter_map(|(rack, _)| rack.platform())
            .collect();
        assert_eq!(visible, Platform::H700_VISIBLE.to_vec());
    }

    #[test]
    fn peer_follow_lookup_rejects_non_product_platform_indices() {
        let mut app = App::new(Vec::new());
        for platform in [Platform::Fc, Platform::Sfc, Platform::Md] {
            assert!(
                app.find_follow_cart(platform.index() as u8, 0, [0u8; 32]).is_none(),
                "unsupported peer platform was mapped into the H700 shelf"
            );
        }
    }
}
"""
    if "mod h700_product_platform_visibility_tests" in app:
        raise RuntimeError("H700 App visibility tests already exist")
    app += chr(10) + app_tests
    # Documentation may still name Platform::ALL; only code must be filtered.
    remaining = [
        line for line in app.split("\n")
        if "Platform::ALL" in line and not line.lstrip().startswith("///")
    ]
    if remaining:
        raise RuntimeError("unfiltered Platform::ALL remains in the H700 App")
    app_path.write_text(app, encoding="utf-8")

    collection_path = source / "crates/slot/src/collection.rs"
    collection = collection_path.read_text(encoding="utf-8")
    collection_count = collection.count("Platform::ALL")
    if collection_count != 1:
        raise RuntimeError(f"Linkslot collection platform parser changed: expected 1 Platform::ALL reference, found {collection_count}")
    collection = collection.replace("Platform::ALL", "Platform::H700_VISIBLE")

    export_anchor = '    let games_dir = root.join("Games").join(platform.dir_name());'
    export_guard = (
        '    if !platform.is_h700_visible() {\n'
        '        return Err("H700 collections support only GBA, GB and GBC".to_string());\n'
        '    }\n'
        + export_anchor
    )
    if collection.count(export_anchor) != 1:
        raise RuntimeError("collection export_platform entry anchor changed")
    collection = collection.replace(export_anchor, export_guard, 1)

    collection_tests = r"""

#[cfg(test)]
mod h700_collection_platform_visibility_tests {
    use super::*;

    #[test]
    fn package_platform_parser_accepts_only_gba_gb_gbc() {
        assert_eq!(platform("GBA"), Some(Platform::Gba));
        assert_eq!(platform("gb"), Some(Platform::Gb));
        assert_eq!(platform("Gbc"), Some(Platform::Gbc));
        for unsupported in ["FC", "SFC", "MD", "Arcade", "NeoGeo"] {
            assert!(platform(unsupported).is_none(), "accepted {unsupported}");
        }
    }

    #[test]
    fn platform_export_rejects_non_product_platforms_before_filesystem_lookup() {
        let root = tempfile::tempdir().unwrap();
        let status = Arc::new(Mutex::new(Status::default()));
        let cancel = Arc::new(AtomicBool::new(false));
        for platform in [Platform::Fc, Platform::Sfc, Platform::Md] {
            let error = export_platform(root.path(), platform, &status, &cancel).unwrap_err();
            assert!(
                error.contains("H700 collections support only"),
                "wrong rejection for {platform:?}: {error}"
            );
        }
    }
}
"""
    if "mod h700_collection_platform_visibility_tests" in collection:
        raise RuntimeError("H700 collection visibility tests already exist")
    collection += chr(10) + collection_tests
    if "Platform::ALL" in collection:
        raise RuntimeError("unfiltered Platform::ALL remains in H700 collection code")
    collection_path.write_text(collection, encoding="utf-8")


def patch_h700_web_platform_scope(source: Path) -> None:
    """Route Linkslot Web ROM and save management through the H700 platform allowlist."""
    roms_path = source / "crates/slot/src/web/roms.rs"
    roms = roms_path.read_text(encoding="utf-8")
    roms_old = """    let Some(platform) = slot_store::Platform::ALL
        .into_iter()
        .find(|platform| platform.dir_name().eq_ignore_ascii_case(parts[1]))
    else {
        return Err(Response::error(400, "未知机种"));
    };
"""
    roms_new = """    let Some(platform) = crate::collection::platform(parts[1]) else {
        return Err(Response::error(400, "未知机种"));
    };
"""
    if roms.count(roms_old) != 1:
        raise RuntimeError("Web ROM metadata platform parser no longer matches pinned Linkslot")
    roms = roms.replace(roms_old, roms_new)
    roms_tests = r"""

#[cfg(test)]
mod h700_web_rom_platform_scope_tests {
    use super::*;

    #[test]
    fn web_rom_sidecar_api_rejects_non_product_platform_paths() {
        assert!(parse_rom_value("Games/GBA/Game.gba").is_ok());
        assert!(parse_rom_value("Games/GB/Game.gb").is_ok());
        assert!(parse_rom_value("Games/GBC/Game.gbc").is_ok());
        for platform in ["FC", "SFC", "MD", "Arcade", "NeoGeo"] {
            let path = format!("Games/{platform}/Game.rom");
            assert!(parse_rom_value(&path).is_err(), "accepted {path}");
        }
    }
}
"""
    if "mod h700_web_rom_platform_scope_tests" in roms:
        raise RuntimeError("Web ROM H700 platform tests already exist")
    roms += chr(10) + roms_tests
    roms_path.write_text(roms, encoding="utf-8")

    play_path = source / "crates/slot/src/web/play.rs"
    play = play_path.read_text(encoding="utf-8")
    play_old = """    let platform = slot_store::Platform::ALL
        .into_iter()
        .find(|platform| platform.dir_name().eq_ignore_ascii_case(parts[1]))
        .ok_or_else(|| localized_error(shared, 400, "web_api.error.rom_platform"))?;
"""
    play_new = """    let platform = crate::collection::platform(parts[1])
        .ok_or_else(|| localized_error(shared, 400, "web_api.error.rom_platform"))?;
"""
    if play.count(play_old) != 1:
        raise RuntimeError("browser-play platform parser no longer matches pinned Linkslot")
    play = play.replace(play_old, play_new)
    play_path.write_text(play, encoding="utf-8")

    saves_path = source / "crates/slot/src/web/saves.rs"
    saves = saves_path.read_text(encoding="utf-8")
    states_old = '    for (platform, platform_dir) in read_dirs(&root.join("States")) {'
    states_new = (
        '    for (platform, platform_dir) in read_dirs(&root.join("States"))\n'
        '        .into_iter()\n'
        '        .filter(|(platform, _)| crate::collection::platform(platform).is_some())\n'
        '    {'
    )
    battery_old = '    for (platform, platform_dir) in read_dirs(&root.join("Saves")) {'
    battery_new = (
        '    for (platform, platform_dir) in read_dirs(&root.join("Saves"))\n'
        '        .into_iter()\n'
        '        .filter(|(platform, _)| crate::collection::platform(platform).is_some())\n'
        '    {'
    )
    if saves.count(states_old) != 1 or saves.count(battery_old) != 1:
        raise RuntimeError("Web save scanner loops no longer match pinned Linkslot")
    saves = saves.replace(states_old, states_new).replace(battery_old, battery_new)
    saves_tests = r"""

#[cfg(test)]
mod h700_web_save_listing_scope_tests {
    use super::*;

    #[test]
    fn save_manager_lists_only_h700_platforms() {
        let root = tempfile::tempdir().unwrap();
        for platform in ["GBA", "GB", "GBC", "FC", "SFC", "MD"] {
            let state_dir = root.path().join("States").join(platform).join("mgba").join("Game");
            std::fs::create_dir_all(&state_dir).unwrap();
            std::fs::write(state_dir.join("resume.state"), b"state").unwrap();
            let save_dir = root.path().join("Saves").join(platform);
            std::fs::create_dir_all(&save_dir).unwrap();
            std::fs::write(save_dir.join("Game.sav"), b"save").unwrap();
        }
        let result = scan(root.path());
        assert_eq!(result.units.len(), 3);
        assert!(result.units.iter().all(|unit| {
            ["GBA", "GB", "GBC"].contains(&unit.platform.as_str())
        }));
        assert_eq!(result.battery, 3);
    }
}
"""
    if "mod h700_web_save_listing_scope_tests" in saves:
        raise RuntimeError("Web save H700 scope tests already exist")
    saves += chr(10) + saves_tests
    saves_path.write_text(saves, encoding="utf-8")

    paths_path = source / "crates/slot/src/web/paths.rs"
    paths = paths_path.read_text(encoding="utf-8")
    path_anchor = """    if segments.len() < 2 {
        return Err(PathReject::new(400, "路径缺少文件名"));
    }
"""
    path_guard = path_anchor + """    let platform = segments.get(1).map(String::as_str).unwrap_or("");
    if crate::collection::platform(platform).is_none() {
        return Err(PathReject::new(403, "H700 存档管理仅支持 GBA、GB、GBC"));
    }
"""
    if paths.count(path_anchor) != 1:
        raise RuntimeError("Web save path validation anchor no longer matches pinned Linkslot")
    paths = paths.replace(path_anchor, path_guard)
    path_tests = r"""

#[cfg(test)]
mod h700_save_path_scope_tests {
    use super::*;

    #[test]
    fn save_file_api_rejects_non_product_platforms() {
        assert!(validate("States/GBA/mgba/Game/resume.state").is_ok());
        assert!(validate("States/gb/mgba/Game/resume.state").is_ok());
        assert!(validate("Saves/GBC/Game.sav").is_ok());
        for path in [
            "States/FC/mgba/Game/resume.state",
            "States/SFC/mgba/Game/resume.state",
            "Saves/MD/Game.sav",
        ] {
            assert!(validate(path).is_err(), "accepted {path}");
        }
    }
}
"""
    if "mod h700_save_path_scope_tests" in paths:
        raise RuntimeError("Web save path H700 scope tests already exist")
    paths += chr(10) + path_tests
    paths_path.write_text(paths, encoding="utf-8")


def normalize_platform_vocabulary(source: Path) -> None:
    """Remove references to Platform variants the persistent model lacks.

    Upstream trees (1.1.15 in particular) still name Arcade/Neogeo after their
    own model stopped defining them. The rule is derived from the model, not
    from a fixed file list:
      * a match arm whose left side is only unknown Platform variants is dropped;
      * matches!(x, A | B) over only unknown variants becomes false;
      * any remaining bare reference becomes Platform::Gba, so callers that
        switch on a non-Platform key keep their exhaustive match.
    Known variants are never touched; 1.0.49 has no such reference, so this is
    a no-op there.
    """
    model = source / "crates/slot-model/src/machine.rs"
    unknown_names = {"Arcade", "Neogeo"}
    ident = re.compile(r"Platform::([A-Z][A-Za-z0-9]*)")
    for path in sorted((source / "crates").rglob("*.rs")):
        # The model itself is ours; never rewrite it.
        if path == model:
            continue
        original = path.read_text(encoding="utf-8")
        if "Platform::BUILTIN" in original:
            original = original.replace("Platform::BUILTIN", "Platform::ALL")
            path.write_text(original, encoding="utf-8")
        out = []
        changed = False
        lines = original.splitlines(keepends=True)
        index = 0
        while index < len(lines):
            line = lines[index]
            unknown = [name for name in ident.findall(line) if name in unknown_names]
            if not unknown:
                out.append(line)
                index += 1
                continue
            stripped = line.lstrip()
            if (stripped.startswith("Platform::") and "=>" in line and
                    not any(name not in unknown_names for name in ident.findall(line))):
                # Drop the whole arm. A block arm keeps its body on the
                # following lines, so follow the brace depth to its end.
                depth = line.count("{") - line.count("}")
                index += 1
                while depth > 0 and index < len(lines):
                    depth += lines[index].count("{") - lines[index].count("}")
                    index += 1
                changed = True
                continue
            for name in unknown:
                line = line.replace("Platform::" + name, "Platform::Gba")
            changed = True
            out.append(line)
            index += 1
        text = "".join(out)
        for pattern in (
            "matches!(platform, Platform::Gba | Platform::Gba)",
        ):
            if pattern in text:
                text = text.replace(pattern, "false")
        if changed or text != original:
            path.write_text(text, encoding="utf-8")
def extend_quick_row_vocabulary(source: Path) -> None:
    """Add the thirteen 1.1.15 rows to the snapshot's own crate copy.

    The shared crate stays at the 1.0.49 vocabulary because upstream 1.0.49
    matches QuickRow exhaustively. Only the 1.1.15 tree gets these rows.
    """
    ui = source / "crates/slot-ui/src/quick_menu.rs"
    if not ui.is_file() or "row.menu_icon(), row.menu_badge()" not in ui.read_text(encoding="utf-8"):
        return
    path = source / "crates/slot-quick-menu/src/lib.rs"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if "ControlPlatformDefault," in text:
        return

    names = [
        "ControlPlatformDefault", "ControlPlatformGba", "ControlPlatformGb",
        "ControlPlatformGbc", "ControlPlatformFc", "ControlPlatformSfc",
        "ControlPlatformMd", "ControlPlatformArcade", "ControlPlatformNeogeo",
        "ControlReset", "ShelfJump", "TateFlip",
    ]
    keys = [
        "control_platform_default", "control_platform_gba", "control_platform_gb",
        "control_platform_gbc", "control_platform_fc", "control_platform_sfc",
        "control_platform_md", "control_platform_arcade", "control_platform_neogeo",
        "control_reset", "shelf_jump", "tate_flip",
    ]

    variants = "".join("    %s,\n" % name for name in names)
    anchor = "\n}\n\nimpl QuickRow {\n"
    if text.count(anchor) != 1:
        raise RuntimeError("slot-quick-menu enum anchor changed")
    text = text.replace(anchor, "\n" + variants + "}\n\nimpl QuickRow {\n", 1)

    const = (
        "    /// Per-platform control rows (1.1.15 vocabulary).\n"
        "    /// H700 surfaces only the GBA/GB/GBC rows.\n"
        "    pub const CONTROL_PLATFORMS: [QuickRow; 9] = [\n"
        + "".join("        QuickRow::%s,\n" % name for name in names[:9])
        + "    ];\n\n"
    )
    text = text.replace("impl QuickRow {\n", "impl QuickRow {\n" + const, 1)

    key_arms = "".join(
        '            QuickRow::%s => "device.quick.label.%s",\n' % (name, key)
        for name, key in zip(names, keys)
    )
    key_anchor = '            QuickRow::SplitLink => "device.quick.label.split_link",\n'
    if text.count(key_anchor) != 1:
        raise RuntimeError("slot-quick-menu key anchor changed")
    text = text.replace(key_anchor, key_anchor + key_arms, 1)

    glyph_arms = "".join("            QuickRow::%s => '•',\n" % name for name in names)
    glyph_anchor = "            QuickRow::FastForward | QuickRow::FastForwardSound =>"
    if text.count(glyph_anchor) != 1:
        raise RuntimeError("slot-quick-menu glyph anchor changed")
    text = text.replace(glyph_anchor, glyph_arms + glyph_anchor, 1)

    zh_arms = "".join('            QuickRow::%s => "控",\n' % name for name in names)
    zh_anchor = '            QuickRow::Language => "语",\n'
    if text.count(zh_anchor) != 1:
        raise RuntimeError("slot-quick-menu zh icon anchor changed")
    text = text.replace(zh_anchor, zh_anchor + zh_arms, 1)

    en_arms = "".join('            QuickRow::%s => "C",\n' % name for name in names)
    en_anchor = '            QuickRow::Language => "L",\n'
    if text.count(en_anchor) != 1:
        raise RuntimeError("slot-quick-menu en icon anchor changed")
    text = text.replace(en_anchor, en_anchor + en_arms, 1)

    path.write_text(text, encoding="utf-8")

def apply(source: Path, crate_root: Path) -> None:
    source = source.resolve()
    crate_root = crate_root.resolve()
    if not (source / ".git").exists():
        raise RuntimeError(f"not a Git checkout: {source}")
    actual = run_git(source, "rev-parse", "HEAD")
    if actual != PINNED_SNAPSHOT:
        if os.environ.get("H700_LINKSLOT_ALLOW_UNPINNED") != "1":
            raise RuntimeError(
                f"Linkslot snapshot pin mismatch: expected {PINNED_SNAPSHOT}, got {actual}"
            )
        print(f"WARNING: unpinned snapshot {actual} (probe mode)")
    workspace = (source / "Cargo.toml").read_text(encoding="utf-8")
    if 'version = "1.0.49"' not in workspace:
        if os.environ.get("H700_LINKSLOT_ALLOW_UNPINNED") != "1":
            raise RuntimeError("source workspace is not Linkslot 1.0.49")
        print("WARNING: workspace version is not 1.0.49 (probe mode)")
    if 'members = ["crates/*"]' not in workspace:
        raise RuntimeError("Linkslot workspace no longer uses crates/* auto-members")

    for name in UPSTREAM_CRATES:
        dest = source / "crates" / name
        if not dest.is_dir():
            raise RuntimeError(f"upstream crate directory missing: {dest}")
        replace_upstream_package(crate_root / name, dest)

    # This state crate is extracted from the pure FacesLang section of
    # crates/slot/src/frontend.rs; it has no corresponding upstream package.
    add_new_package(crate_root / "slot-frontend-state", source / "crates/slot-frontend-state")
    add_new_package(crate_root / "slot-core-picker", source / "crates/slot-core-picker")
    add_new_package(crate_root / "slot-link-state", source / "crates/slot-link-state")
    add_new_package(crate_root / "slot-link-kind", source / "crates/slot-link-kind")

    add_new_package(crate_root / "slot-video-mode", source / "crates/slot-video-mode")
    add_new_package(crate_root / "slot-rom-id", source / "crates/slot-rom-id")
    add_new_package(crate_root / "slot-game-search", source / "crates/slot-game-search")
    add_new_package(crate_root / "slot-hold-state", source / "crates/slot-hold-state")
    add_new_package(crate_root / "slot-quick-menu", source / "crates/slot-quick-menu")
    extend_quick_row_vocabulary(source)

    normalize_platform_vocabulary(source)

    video_mode_path = source / "crates/slot/src/video_mode.rs"
    video_mode_path.write_text(
        """use std::path::Path;

use slot_store::{ini, Platform};
pub use slot_video_mode::VideoMode;

pub const VIDEO_MODE_FILE: &str = "linkSlot/Config/video_mode.txt";

pub fn video_mode_for(root: &Path, stem: &str) -> VideoMode {
    ini::value(root, VIDEO_MODE_FILE, stem)
        .as_deref()
        .and_then(VideoMode::parse)
        .unwrap_or_default()
}

pub fn write_video_mode(root: &Path, stem: &str, mode: VideoMode) -> std::io::Result<()> {
    ini::write(root, VIDEO_MODE_FILE, stem, mode.as_str())
}

pub fn source_rect(platform: Platform, mode: VideoMode) -> [f32; 4] {
    slot_video_mode::source_rect(platform.frame(), platform.picture(), mode)
}
""",
        encoding="utf-8",
    )

    link_kind_path = source / "crates/slot/src/link_kind.rs"
    link_kind_path.write_text(
        "pub use slot_link_kind::{armgba_link_carried, armgba_port, link_carried, link_kind, serial_option, LinkKind};" + chr(10),
        encoding="utf-8",
    )
    link_state_path = source / "crates/slot/src/link_state.rs"
    link_state_path.write_text(
        "pub use slot_link_state::{is_pair, local, pair, same_bios};" + chr(10),
        encoding="utf-8",
    )
    core_picker_path = source / "crates/slot/src/core_picker.rs"
    core_picker_path.write_text(
        "pub use slot_core_picker::{Chip, CorePicker, Outcome, Press, ThreeLayout, "
        "CLOSE_MS, HOP_MS, LIFT_MS, OPEN_MS, SLIDE_MS};" + chr(10),
        encoding="utf-8",
    )
    game_search_path = source / "crates/slot/src/game_search.rs"
    original_game_search = game_search_path.read_text(encoding="utf-8")
    test_start = original_game_search.find("#[cfg(test)]")
    test_block = original_game_search[test_start:] if test_start >= 0 else ""
    game_search_path.write_text(
        """use slot_game_search::{GameSearchIndex as NoStdGameSearchIndex, PinyinProvider, SearchEntry};
use slot_store::{pinyin, Cart, Platform};

pub use slot_game_search::{CandidatePage, CANDIDATES_PER_PAGE};
pub type SearchHit = slot_game_search::SearchHit<Platform>;

struct SlotStorePinyin;

impl PinyinProvider for SlotStorePinyin {
    fn first_reading(&self, ch: char) -> Option<String> {
        pinyin::first_reading(ch).map(str::to_string)
    }

    fn readings(&self, ch: char) -> Vec<String> {
        pinyin::readings(ch)
            .split(',')
            .filter(|reading| !reading.is_empty())
            .map(str::to_string)
            .collect()
    }
}

#[derive(Clone, Debug, Default)]
pub struct GameSearchIndex(NoStdGameSearchIndex<Platform>);

impl GameSearchIndex {
    pub fn build<'a>(
        carts: impl Iterator<Item = (usize, usize, Platform, &'a Cart)>,
    ) -> GameSearchIndex {
        let entries = carts.map(|(shelf, index, platform, cart)| SearchEntry {
            shelf,
            index,
            platform,
            stem: cart.stem.as_str(),
            title: cart.title.as_str(),
        });
        GameSearchIndex(NoStdGameSearchIndex::build(entries, &SlotStorePinyin))
    }

    pub fn candidates(&self, composition: &str, page: usize, per_page: usize) -> CandidatePage {
        self.0.candidates(composition, page, per_page)
    }

    pub fn hits(&self, query: &str) -> Vec<SearchHit> {
        self.0.hits(query)
    }
}

""" + test_block,
        encoding="utf-8",
    )

    rom_id_path = source / "crates/slot/src/rom_id.rs"
    original_rom_id = rom_id_path.read_text(encoding="utf-8")
    test_start = original_rom_id.find("#[cfg(test)]")
    test_block = original_rom_id[test_start:] if test_start >= 0 else ""
    rom_id_path.write_text(
        """use std::fs::File;
use std::io::Read;
use std::path::Path;

pub use slot_rom_id::{digest_bytes, digest_from_hex, digest_hex, is_sha256, sha256_hex, Digest, RomHasher};

const BUFFER: usize = 1024 * 1024;

pub fn digest_file(path: &Path) -> std::io::Result<Digest> {
    digest_reader(File::open(path)?)
}

pub fn digest_reader<R: Read>(mut reader: R) -> std::io::Result<Digest> {
    let mut hasher = RomHasher::new();
    let mut buffer = vec![0u8; BUFFER];
    loop {
        let read = reader.read(&mut buffer)?;
        if read == 0 {
            break;
        }
        hasher.update(&buffer[..read]);
    }
    Ok(hasher.finalize())
}

pub fn sha256_file(path: &Path) -> std::io::Result<String> {
    Ok(digest_hex(&digest_file(path)?))
}

pub fn sha256_reader<R: Read>(reader: R) -> std::io::Result<String> {
    Ok(digest_hex(&digest_reader(reader)?))
}

""" + test_block,
        encoding="utf-8",
    )

    patch_frontend(source)
    patch_h700_platform_visibility(source)
    patch_h700_web_platform_scope(source)
    patch_session_power_led(source)

    paths = [
        "crates/slot-input",
        "crates/slot-model",
        "crates/slot-frontend-state",
        "crates/slot-core-picker",
        "crates/slot-link-state",
        "crates/slot-link-kind",
        "crates/slot-video-mode",
        "crates/slot-rom-id",
        "crates/slot-game-search",
        "crates/slot-hold-state",
        "crates/slot-i18n",
        "crates/slot-quick-menu",
        "crates/slot-ui/Cargo.toml",
        "crates/slot-ui/src/quick_menu.rs",
        "crates/slot-ui/src/lib.rs",
        "crates/slot/src/game_search.rs",
        "crates/slot/src/rom_id.rs",
        "crates/slot/src/video_mode.rs",
        "crates/slot/src/link_kind.rs",
        "crates/slot/src/link_state.rs",
        "crates/slot/Cargo.toml",
        "crates/slot/src/frontend.rs",
        "crates/slot/src/app.rs",
        "crates/slot/src/collection.rs",
        "crates/slot/src/web/roms.rs",
        "crates/slot/src/web/play.rs",
        "crates/slot/src/web/saves.rs",
        "crates/slot/src/web/paths.rs",
        "crates/slot-store/src/scan.rs",
        "crates/slot/src/core_picker.rs",
        "crates/slot/src/session.rs",
    ]
    changed = run_git(source, "status", "--short", "--", *paths)
    if not changed:
        raise RuntimeError("business/state overlay produced no source changes")
    run_git(source, "diff", "--check", "--", *paths)
    print("Applied persistent H700 no_std Linkslot packages to the isolated 1.0.49 checkout:")
    print(changed)
    print("The repository's upstream/linkslot branch is not modified by this host-only tool.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--crate-root", required=True, type=Path)
    args = parser.parse_args()
    apply(args.source, args.crate_root)


if __name__ == "__main__":
    main()
