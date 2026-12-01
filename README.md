# Linkslot Pico for H700

面向 **Anbernic RG34XX（非 SP）/ Allwinner H700** 的低功耗裸机游戏平台。目标是开机直接进入 Linkslot，首期只支持 GB / GBC / GBA；不启动完整 Linux，不依赖 Linux suspend，也不设计 eMMC 回退。

本项目借鉴 GammaOS Pico / LK 的裸机运行架构，但**不移植其完整前端**。Linkslot 是唯一 UI 与用户功能来源，H700 的启动链、BSP/HAL 与硬件所有权由本项目实现。

## 架构方向

- **C + ARM 汇编：** LK/BL33、启动与异常入口、H700 BSP/HAL、内存和设备资源所有权。
- **Rust `no_std`：** Linkslot 前端业务、菜单、游戏库、配置和用户工作流。
- **C/C++：** 静态模拟器核心，通过窄而版本化的 Core ABI 接入。
- **Python / Shell：** 仅用于主机侧审计、构建和 CI，不进入设备运行路径。

## 当前状态

项目仍处于最小 LK 启动验证阶段，尚无可刷写发行版。CI、静态分析或模拟执行通过，不代表 H700 硅片上的启动、内存所有权或外设访问已验证。任何首次 payload 执行都必须单独通过安全门并获得明确授权。

## 接手入口

1. [仓库索引](docs/INDEX.md)：接手顺序、目录地图、CI 与专题文档导航。
2. [当前状态](docs/CURRENT-STATE.md)：唯一现状源、当前阻断项和安全门。
3. [执行准则](docs/DEVELOPMENT-EXECUTION-PRINCIPLES.md)：任务优先级、停止条件与执行边界。
4. [设计决策](docs/decisions.md)：产品范围、存档、电源键、网络与语言分层。
5. 修改文档前必须阅读 [文档规则](docs/DOCUMENTATION-RULES.md)。

过程证据保存在 [逐日日志](docs/journal/)，专项技术结论见 [文档索引](docs/INDEX.md#专题文档)。