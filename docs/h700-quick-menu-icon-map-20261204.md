# QuickRow → MenuIcon 映射（草案，2026-12-04）

1.1.15 的 slot-ui 渲染层调用 QuickRow::menu_icon()/menu_badge()，而 overlay 把 QuickRow 移进了 no_std crate 并 re-export；Rust 不允许为外部类型加固有方法，因此必须改成自由函数或本地适配。

本表按**名字对齐**：把上游 impl QuickRow 中已有的 menu_icon 映射套到我们 89 个变体上。

- matched（57）：上游有同名映射，可直接沿用。
- needs decision（32）：H700 独有行，或上游用多行匹配未被捕获，需要确认图标语义。

## 建议实现路径

在 overlay 切掉枚举时，把紧随其后的 impl QuickRow { menu_icon, menu_badge } 抽出来改写为自由函数：

    pub fn menu_icon(row: QuickRow) -> MenuIcon { match row { … } }
    pub fn menu_badge(row: QuickRow) -> Badge { match row { … } }

调用点改为 crate::quick_menu::menu_icon(row)。这样上游语义原样保留，编译器只对缺失变体报错，再逐条补。

## 表

| QuickRow | MenuIcon | 状态 |
|---|---|---|
| `FastForward` | `FastForward` | matched |
| `FastForwardSound` | `Speaker` | matched |
| `Screen` | `Monitor` | matched |
| `Rumble` | `Rumble` | matched |
| `DateTime` | `Clock` | matched |
| `Mods` | `Grid` | matched |
| `About` | `Info` | matched |
| `SystemUpgrade` | `Update` | matched |
| `GbaShader` | `ShaderGba` | matched |
| `GbShader` | `ShaderGb` | matched |
| `ColourCorrection` | `Colour` | matched |
| `Brightness` | _TBD_ | needs decision |
| `BlueLight` | _TBD_ | needs decision |
| `Game` | `Cart` | matched |
| `SaveSettings` | _TBD_ | needs decision |
| `LoadGba` | _TBD_ | needs decision |
| `SaveGba` | _TBD_ | needs decision |
| `LoadGb` | _TBD_ | needs decision |
| `SaveGb` | _TBD_ | needs decision |
| `LoadGbc` | _TBD_ | needs decision |
| `SaveGbc` | _TBD_ | needs decision |
| `Recents` | `History` | matched |
| `Turbo` | `Turbo` | matched |
| `Rewind` | `Rewind` | matched |
| `GbPalettes` | _TBD_ | needs decision |
| `ButtonLayout` | `Layout` | matched |
| `RomTitle` | `Text` | matched |
| `FallbackCover` | `Cover` | matched |
| `LidTimeout` | `Calendar` | matched |
| `ButtonSettings` | _TBD_ | needs decision |
| `SystemSettings` | `Gear` | matched |
| `Shortcuts` | `Keyboard` | matched |
| `Network` | `Router` | matched |
| `Wifi` | `Wifi` | matched |
| `Web` | `Web` | matched |
| `SyncStorage` | `Cloud` | matched |
| `ShelfKeys` | `Arrows` | matched |
| `ShelfPrev` | `Prev` | matched |
| `ShelfNext` | `Next` | matched |
| `ShelfFav` | `Star` | matched |
| `ShortcutMap` | `Map` | matched |
| `ShortcutSaveState` | `Save` | matched |
| `ShortcutLoadState` | `Load` | matched |
| `ShortcutBrightnessUp` | _TBD_ | needs decision |
| `ShortcutBrightnessDown` | _TBD_ | needs decision |
| `ShortcutBlueLightDown` | _TBD_ | needs decision |
| `ShortcutBlueLightUp` | `Moon` | matched |
| `ShortcutColorCorrection` | `Colour` | matched |
| `ShortcutPaletteBack` | _TBD_ | needs decision |
| `ShortcutPaletteNext` | _TBD_ | needs decision |
| `ShortcutShaderNext` | `Shader` | matched |
| `ShortcutShaderBack` | `Shader` | matched |
| `ShortcutFastForward` | `FastForward` | matched |
| `ShortcutRewind` | `Rewind` | matched |
| `ControlUp` | _TBD_ | needs decision |
| `ControlDown` | _TBD_ | needs decision |
| `ControlLeft` | _TBD_ | needs decision |
| `ControlRight` | `DPad` | matched |
| `ControlA` | _TBD_ | needs decision |
| `ControlB` | _TBD_ | needs decision |
| `ControlSelect` | _TBD_ | needs decision |
| `ControlStart` | `Gamepad` | matched |
| `ControlL` | `Shoulder` | matched |
| `ControlR` | `Shoulder` | matched |
| `ControlTurboA` | `Turbo` | matched |
| `ControlTurboB` | `Turbo` | matched |
| `ControlPreset` | `Layout` | matched |
| `SyncContent` | `Content` | matched |
| `CartTransfer` | `Transfer` | matched |
| `ShortcutReset` | `Reset` | matched |
| `DisplayPanel` | `MonitorSun` | matched |
| `DisplayEffects` | `Palette` | matched |
| `Shelf` | `Home` | matched |
| `ShelfLook` | `Cover` | matched |
| `DefaultLoad` | _TBD_ | needs decision |
| `DefaultSave` | _TBD_ | needs decision |
| `FcMask` | _TBD_ | needs decision |
| `GbMask` | _TBD_ | needs decision |
| `GbcMask` | _TBD_ | needs decision |
| `SfcMask` | `Mask` | matched |
| `Masks` | _TBD_ | needs decision |
| `Theme` | _TBD_ | needs decision |
| `ThemeDefault` | _TBD_ | needs decision |
| `ThemeWeb` | _TBD_ | needs decision |
| `ThemeWarm` | `Theme` | matched |
| `HotspotBand` | `Hotspot` | matched |
| `Language` | `Globe` | matched |
| `CpuPerformance` | _TBD_ | needs decision |
| `SplitLink` | `Link` | matched |
## 1.1.15 的 QuickRow 词汇缺口（2026-12-04）

编译推进到 `slot` 后，App 引用了我们 crate 没有的 13 个成员：

`CONTROL_PLATFORMS`、`ControlPlatform{Default,Gba,Gb,Gbc,Fc,Sfc,Md,Arcade,Neogeo}`、`ControlReset`、`ShelfJump`、`TateFlip`。

这属于按平台分页的按键设置功能（1.1.15 新增）。移植时需要同时给出：行标签、页面归属、持久化键，以及 H700 的可见性（只显示 GBA/GB/GBC 三行；Fc/Sfc/Md/Arcade/Neogeo 仅保留兼容）。
