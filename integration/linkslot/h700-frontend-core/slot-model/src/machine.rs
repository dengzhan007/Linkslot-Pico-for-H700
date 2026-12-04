//! 机种表：`Platform` 枚举 + 6 条 `Machine` 数据。
//!
//! 设计约束：
//! - `Platform` 保留**枚举**（而不是 newtype），这样 `match` 仍然能被编译器检查完整性；
//!   数据统一从 [`MACHINES`] 取，新增机种只需「加变体 + 加一条表项」。
//! - `MACHINES` 的顺序就是历史落盘槽序，**只能追加**（`slot.state` 的旧格式依赖它）。
//! - `Platform::ALL` 与 `MACHINES` 必须一一对应，由 `tests/registry.rs` 守住。

use alloc::{string::String, vec::Vec};

#[cfg(feature = "host-compat")]
use std::path::Path;

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, Default)]
pub enum Platform {
    #[default]
    Gba,
    Gb,
    Gbc,
    /// Famicom/NES.
    Fc,
    /// Super Famicom / SNES.
    Sfc,
    /// Mega Drive / Genesis.
    Md,
    /// Arcade vocabulary kept so upstream code that names these platforms
    /// still compiles. H700 never exposes or launches them: they are absent
    /// from ALL, H700_VISIBLE and is_h700_visible().
    Arcade,
    /// See [`Platform::Arcade`].
    Neogeo,
}

/// 稳定机种标识：落盘、云端路径、SQLite 里使用的那串大写目录名（如 `GBA`）。
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Debug)]
pub struct MachineId(pub &'static str);

impl MachineId {
    pub fn as_str(self) -> &'static str {
        self.0
    }

    /// 小写形式，用于 INI key 等场合（`GBA` → `gba`）。
    pub fn key(self) -> String {
        self.0.to_ascii_lowercase()
    }
}

/// 机种美术资源（v1.0.0 仅登记文件名，P3-15 由加载器消费）。
#[derive(Clone, Copy, Debug)]
pub struct MachineArt {
    pub board: &'static str,
    pub cart: &'static str,
    pub label: &'static str,
    pub slot_back: &'static str,
}

/// 快捷菜单里该机种可用的开关。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum QuickSwitch {
    LoadState,
    SaveState,
    Shader,
    Palette,
}

/// 一个机种的全部元数据。
#[derive(Debug)]
pub struct Machine {
    pub id: MachineId,
    /// 卡内目录名，也是 `Games/`、`Saves/`、`States/` 的子目录名。
    pub dir: &'static str,
    /// 英文长名（About / 诊断用）。
    pub name: &'static str,
    pub rom_ext: &'static [&'static str],
    /// 渲染表面尺寸。
    pub canvas: (u32, u32),
    /// 封面几何尺寸（机器的形状，不是画面）。
    pub picture: (u32, u32),
    /// 可运行该机种的核心 id（按推荐顺序）。
    pub cores: &'static [&'static str],
    pub default_core: &'static str,
    pub art: MachineArt,
    /// 叠加层目录名（`Overlay/<name>`），没有则为 None。
    pub overlay: Option<&'static str>,
    pub quick: &'static [QuickSwitch],
    /// 是否参与 GB 调色板。
    pub palette: bool,
}

pub const GBA: Machine = Machine {
    id: MachineId("GBA"),
    dir: "GBA",
    name: "Game Boy Advance",
    rom_ext: &["gba"],
    canvas: (240, 160),
    picture: (240, 160),
    cores: &["mgba", "gpsp"],
    default_core: "mgba",
    art: MachineArt {
        board: "board.svg",
        cart: "gba_cart.png",
        label: "sticker.svg",
        slot_back: "slot_back_gba.png",
    },
    overlay: None,
    quick: &[QuickSwitch::LoadState, QuickSwitch::SaveState, QuickSwitch::Shader],
    palette: false,
};

pub const GB: Machine = Machine {
    id: MachineId("GB"),
    dir: "GB",
    name: "Game Boy",
    rom_ext: &["gb", "gbc"],
    canvas: (240, 160),
    picture: (160, 144),
    cores: &["mgba"],
    default_core: "mgba",
    art: MachineArt {
        board: "board_gb.svg",
        cart: "gb_cart.png",
        label: "sticker.svg",
        slot_back: "slot_back_gb.png",
    },
    overlay: None,
    quick: &[QuickSwitch::LoadState, QuickSwitch::SaveState, QuickSwitch::Palette],
    palette: true,
};

pub const GBC: Machine = Machine {
    id: MachineId("GBC"),
    dir: "GBC",
    name: "Game Boy Color",
    rom_ext: &["gb", "gbc"],
    canvas: (240, 160),
    picture: (160, 144),
    cores: &["mgba"],
    default_core: "mgba",
    art: MachineArt {
        board: "board_gbc.svg",
        cart: "gbc_cart.png",
        label: "sticker.svg",
        slot_back: "slot_back_gbc.png",
    },
    overlay: None,
    quick: &[QuickSwitch::LoadState, QuickSwitch::SaveState, QuickSwitch::Palette],
    palette: true,
};

pub const FC: Machine = Machine {
    id: MachineId("FC"),
    dir: "FC",
    name: "Famicom",
    rom_ext: &["nes"],
    canvas: (256, 224),
    picture: (256, 224),
    cores: &["fceumm"],
    default_core: "fceumm",
    art: MachineArt {
        board: "board_fc.svg",
        cart: "fc_cart.png",
        label: "sticker.svg",
        slot_back: "slot_back_fc.png",
    },
    overlay: Some("fc"),
    quick: &[QuickSwitch::LoadState, QuickSwitch::SaveState],
    palette: false,
};

pub const SFC: Machine = Machine {
    id: MachineId("SFC"),
    dir: "SFC",
    name: "Super Famicom",
    rom_ext: &["sfc", "smc", "fig"],
    canvas: (256, 224),
    picture: (256, 224),
    cores: &["snes9x", "supafaust"],
    default_core: "snes9x",
    art: MachineArt {
        board: "board.svg",
        cart: "sfc_cart.png",
        label: "sticker.svg",
        slot_back: "slot_back_sfc.png",
    },
    overlay: None,
    quick: &[QuickSwitch::LoadState, QuickSwitch::SaveState],
    palette: false,
};

pub const MD: Machine = Machine {
    id: MachineId("MD"),
    dir: "MD",
    name: "Mega Drive",
    rom_ext: &["md", "gen", "smd", "bin"],
    canvas: (320, 224),
    picture: (320, 224),
    cores: &["genesis_plus_gx"],
    default_core: "genesis_plus_gx",
    art: MachineArt {
        board: "board_md.svg",
        cart: "md_cart.png",
        label: "sticker.svg",
        slot_back: "slot_back_md.png",
    },
    overlay: None,
    quick: &[QuickSwitch::LoadState, QuickSwitch::SaveState],
    palette: false,
};

/// 机种表。顺序即落盘槽序，**只能追加**。
pub const MACHINES: &[Machine] = &[GBA, GB, GBC, FC, SFC, MD];

impl Platform {
    /// The only platforms exposed by the H700 product UI, scanner, search and core picker.
    ///
    /// Keep the wider enum and MACHINES table below for persisted slot-index compatibility.
    /// Device-facing code must enumerate this allowlist instead of Platform::ALL/MACHINES.
    pub const H700_VISIBLE: [Platform; 3] = [Platform::Gba, Platform::Gb, Platform::Gbc];

    /// Whether this platform belongs to the H700 product's visible/launchable scope.
    pub const fn is_h700_visible(self) -> bool {
        matches!(self, Platform::Gba | Platform::Gb | Platform::Gbc)
    }

    /// 顺序必须与 [`MACHINES`] 一致；两者由 `tests/registry.rs` 校验。
    pub const ALL: [Platform; 6] = [
        Platform::Gba,
        Platform::Gb,
        Platform::Gbc,
        Platform::Fc,
        Platform::Sfc,
        Platform::Md,
    ];

    /// Upstream 1.1.15 builds its built-in list from this name; H700 keeps it
    /// equal to ALL so the same six platforms remain the persisted set.
    pub const BUILTIN: [Platform; 6] = Self::ALL;

    pub fn machine(self) -> &'static Machine {
        match self {
            Platform::Gba => &GBA,
            Platform::Gb => &GB,
            Platform::Gbc => &GBC,
            Platform::Fc => &FC,
            Platform::Sfc => &SFC,
            Platform::Md => &MD,
            // Out of product scope: reachable only if a caller that upstream
            // kept for other devices is exercised on H700.
            Platform::Arcade | Platform::Neogeo => {
                panic!("arcade platforms are not available on H700")
            }
        }
    }

    /// 在 [`MACHINES`] 中的位置；历史 `slot.state` 用它做数组下标，不可重排。
    pub fn index(self) -> usize {
        // The hidden arcade variants sit past the persisted range so the six
        // real platforms keep their historical indices.
        match self {
            Platform::Arcade => return 6,
            Platform::Neogeo => return 7,
            _ => {}
        }
        let id = self.machine().id;
        MACHINES
            .iter()
            .position(|m| m.id == id)
            .expect("every Platform must appear in MACHINES")
    }

    pub fn name(self) -> &'static str {
        self.machine().name
    }

    pub fn dir_name(self) -> &'static str {
        self.machine().dir
    }

    pub fn extensions(self) -> &'static [&'static str] {
        self.machine().rom_ext
    }

    /// Filesystem path helper retained only for the original Linux host frontend.
    #[cfg(feature = "host-compat")]
    pub fn accepts(self, path: &Path) -> bool {
        path.extension()
            .and_then(|e| e.to_str())
            .is_some_and(|ext| {
                self.extensions()
                    .iter()
                    .any(|k| ext.eq_ignore_ascii_case(k))
            })
    }

    /// 封面几何。
    pub fn picture(self) -> (u32, u32) {
        self.machine().picture
    }

    /// 核心帧画布。
    pub fn frame(self) -> (u32, u32) {
        self.machine().canvas
    }

}

pub fn machine(platform: Platform) -> &'static Machine {
    platform.machine()
}

pub fn by_id(id: MachineId) -> Option<&'static Machine> {
    MACHINES.iter().find(|m| m.id == id)
}

/// 按目录名查机种（大小写无关）。
pub fn by_dir(dir: &str) -> Option<&'static Machine> {
    MACHINES
        .iter()
        .find(|m| m.dir.eq_ignore_ascii_case(dir))
}

/// H700 product-safe lookup: returns metadata only for GBA, GB or GBC.
pub fn h700_machine_by_dir(dir: &str) -> Option<&'static Machine> {
    Platform::H700_VISIBLE
        .iter()
        .copied()
        .find(|platform| platform.dir_name().eq_ignore_ascii_case(dir))
        .map(|platform| platform.machine())
}

/// H700 product machine catalogue. Use this for device UI and ROM discovery;
/// do not use the compatibility `MACHINES` table for visible product choices.
pub fn h700_machines() -> impl Iterator<Item = &'static Machine> {
    Platform::H700_VISIBLE
        .into_iter()
        .map(|platform| platform.machine())
}

/// 所有机种的 ROM 扩展名（去重后按表顺序）。
pub fn all_rom_ext() -> impl Iterator<Item = &'static str> {
    let mut seen: Vec<&'static str> = Vec::new();
    for m in MACHINES {
        for ext in m.rom_ext {
            if !seen.contains(ext) {
                seen.push(ext);
            }
        }
    }
    seen.into_iter()
}

#[cfg(test)]
mod h700_hidden_platform_vocabulary_tests {
    use super::*;

    #[test]
    fn arcade_variants_stay_out_of_scope() {
        let hidden = [Platform::Arcade, Platform::Neogeo];
        for platform in hidden {
            assert!(!platform.is_h700_visible());
            assert!(!Platform::ALL.contains(&platform));
            assert!(!Platform::H700_VISIBLE.contains(&platform));
        }
        assert_eq!(Platform::Arcade.index(), 6);
        assert_eq!(Platform::Neogeo.index(), 7);
    }

    #[test]
    fn persisted_indices_do_not_move() {
        assert_eq!(Platform::Gba.index(), 0);
        assert_eq!(Platform::Gb.index(), 1);
        assert_eq!(Platform::Gbc.index(), 2);
        assert_eq!(Platform::Fc.index(), 3);
        assert_eq!(Platform::Sfc.index(), 4);
        assert_eq!(Platform::Md.index(), 5);
    }
}
