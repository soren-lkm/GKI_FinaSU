# NX799J（红魔 11 Air / SM8750）ColorOS 17 移植包 GKI 6.6.143 构建

本目录记录对 `NX799J_ColorOS_12.20` 移植包 `Firmware/boot.img` 的只读分析，以及基于
[`muling0721/GKI_FinaSU`](https://github.com/muling0721/GKI_FinaSU) 开源工作流真正从
ACK `android15-6.6` 源码编译 GKI 内核的配置与产物流程。

> 这是**重新编译 GKI 内核**（`Image`），不是从原厂 `boot.img` 里提取内核后二次打包。

## 1. 设备与目标

| 项目 | 值 |
| --- | --- |
| 机型 | 红魔 11 Air（NX799J，SM8750 / sun） |
| 移植包 | ColorOS 17.2 移植包（`NX799J_ColorOS_12.20`） |
| 编译源码 | ACK `common-android15-6.6-2026-10`，真实内核版本 `6.6.143` |
| 伪装版本串 | `6.12.23-android16-5-gb2a876903b49-ab14541642-4k`（一加 15 PLK110 真机格式串） |
| 集成 | **FinaSU + NoMount**；**不集成 SUSFS、不集成 KPM** |
| 产物 | AnyKernel3 zip（刷入 `boot` 分区） |

## 2. 移植包 boot.img 只读分析

使用 [`tools/analyze_boot.py`](tools/analyze_boot.py)（对输入只读）解析
`C:\Users\a\Downloads\NX799J_ColorOS_12.20\Firmware\boot.img`：

| 字段 | 值 |
| --- | --- |
| boot.img 大小 | 100,663,296 字节 |
| boot.img SHA-256 | `ace13b8ff4526ef03448e1315db731525a5b1e78a4053f3bb46af2795a2cc60e` |
| magic / header_version | `ANDROID!` / 4（header_size 1584） |
| kernel_size / kernel_offset | 38,729,088 字节 / 4096 |
| kernel SHA-256 | `96e5b2e4c7198283a7b7adec9c3a20c77e4dd6f051cf575a65761512bb206051` |
| ramdisk_size | 0（ramdisk 在独立的 `init_boot` 分区，AK3 走 `split_boot` → `flash_boot`） |
| cmdline / signature_size | 空 / 0 |
| 原厂 Linux banner | `Linux version 6.6.143-android15-8-zte-1006-4k (kleaf@build-host) ... #1 SMP PREEMPT Thu Jan  1 00:00:00 UTC 1970` |

完整还原结果见 [`boot_analysis.json`](boot_analysis.json)，从内核内嵌 IKCONFIG 解压出的
7,755 行配置见 [`kernel_config.txt`](kernel_config.txt)（SHA-256
`2b15c8afa070dd3651161d5314ea0d27f37b6a7fda9125d3b8760e548a8d2ae9`）。

### 与纯 ACK android15-6.6 GKI 的配置差异

原厂 boot 内配置与纯 ACK GKI 仅 3 处不同（已全部在构建工作流里显式对齐）：

| 配置项 | 纯 GKI 默认 | 原厂 boot（移植包） | 构建处理 |
| --- | --- | --- | --- |
| `CONFIG_JOYSTICK_XPAD_FF` | y | not set | 改写为 `# CONFIG_JOYSTICK_XPAD_FF is not set` |
| `CONFIG_JOYSTICK_XPAD_LEDS` | y | not set | 改写为 `# CONFIG_JOYSTICK_XPAD_LEDS is not set` |
| `CONFIG_MODULE_SIG_PROTECT` | y | not set | 改写为 `# CONFIG_MODULE_SIG_PROTECT is not set` |

关键 ABI/模块兼容选项保持原厂一致：`CONFIG_ARM64_4K_PAGES=y`、`VA_BITS=39`、
`PREEMPT=y`、`CONFIG_MODVERSIONS=y`、`CONFIG_MODULE_SIG=y`、`CONFIG_LTO_NONE=y`、
`CONFIG_CFI_CLANG=y`、`CONFIG_SHADOW_CALL_STACK=y`、`CONFIG_ANDROID_VENDOR_HOOKS=y`、
`CONFIG_KPROBES=y`、`CONFIG_KALLSYMS_ALL=y`、`CONFIG_ZRAM=m`。

## 3. 版本串伪装说明（6.6 源码 → 对外 6.12.23）

用户要求把 `uname -a` / `/proc/version` 的串改成一加 15 完整串
`6.12.23-android16-5-gb2a876903b49-ab14541642-4k`，同时内核仍然是按原厂 6.6.143 源码编译。

- 编译期在 fork 的 `.github/workflows/build.yml`「配置内核名称」步骤追加：
  1. 保留原有 `CLEAN_VERSION` 后缀注入 `common/scripts/setlocalversion`；
  2. 将 `common/Makefile` 的 `KERNELVERSION = ...` 行改写为输入 `version` 的 `x.y.z` 部分
     （本次为 `6.12.23`）。
- **不改** `VERSION / PATCHLEVEL / SUBLEVEL`（仍为 6 / 6 / 143）：`LINUX_VERSION_CODE`、
  `version.h`、源码条件编译仍然是真实 6.6.143。
- `6.6.143` 与 `6.12.23` 均 7 个字符，`UTS_LEN` 不受影响。
- 在 `CONFIG_MODVERSIONS=y` 下，Linux v6.6 的 `same_magic()` 会跳过 release 段，vendor
  `.ko` 兼容性依赖 CRC/ABI 与 `MODVERSIONS/PREEMPT/MODULE_UNLOAD/SMP`，因此不因 release
  字面值变化而失效。
- 构建完成后工作流会校验 `Image` 里的 `Linux version` 前缀必须等于输入的完整版本串，不匹配
  直接失败，避免产物“静默还是 6.6.143”。

## 4. 集成功能清单

| 功能 | 状态 | 说明 |
| --- | --- | --- |
| FinaSU | ✅ | 工作流从 `LyraVoid/FinaSU` 拉取并 in-tree 集成；管理器签名证书由 `get-manager.yml` 对齐 |
| NoMount | ✅ | `use_nomount: true`，在 `common/fs/nomount` 集成内核侧并启用 `CONFIG_NOMOUNT=y`（管理器侧的 NoMount 模块请按上游说明另行安装） |
| SUSFS | ❌ | 明确不要；`enable_susfs: false`、`ksu_mode: 禁用SUSFS` |
| KPM | ❌ | 已确认 FinaSU 无 KPM 实现（KPM 仅 SukiSU-Nova 支持）；按用户决定“保留 FinaSU，放弃 KPM” |
| 一加 HMBird/风驰兼容 shim | ✅（仅 shim） | `supp_op: true` 编译 `hmbird_patch.c`：若 DT 存在 `/soc/oplus,hmbird/version_type` 且为 `HMBIRD_OGKI` 则改写为 `HMBIRD_GKI`；不存在则直接返回。**不是** OPPO 私有风驰调度算法本体 |
| 风驰游戏内核/LunarKernel 调度 | ❌ | 依赖 OPPO 私有调度/渲染/服务整套代码，无法在纯 ACK GKI 上加，按用户“加不了算了”不集成 |
| ZRAM / BBG / 网络增强 / Re-Kernel / 路径隐藏 / CVE 补丁 / Droidspaces | ❌ | 全部关闭，保持与原厂 GKI 行为一致、降低移植包变量 |

## 5. 工作流

新增单配置手动工作流 [`.github/workflows/nx799j-a15-6-6.yml`](../.github/workflows/nx799j-a15-6-6.yml)：

- 直接 `workflow_dispatch`，不经过会构建 17 个 sublevel 的 `kernel-a15-6-6.yml` 矩阵；
- 第一步调用 `get-manager.yml`（FinaSU 正式通道 + NoMount）获取 `ksuCommit` 与管理器证书
  `managerCertSize / managerCertHash`；
- 再调用 `build.yml`：`android15 / 6.6 / 143 / 2026-10`，`version` 传入完整伪装串，
  `artifact_upload_mode: 仅上传 AnyKernel3.zip`；
- AnyKernel3 使用 `WildKernels/AnyKernel3` 的 `gki-2.0` 分支（`block=boot`、
  `is_slot_device=auto`、`split_boot`，boot 无 ramdisk 时走 `flash_boot`）。

## 6. 刷入与验证建议

1. 从 Actions 运行产物下载 AnyKernel3 包并解压/重打包成 zip（或直接使用构建产物里的包）。
2. 刷机前备份当前 `boot` 分区（`dd if=/dev/block/by-name/boot of=...` 或 TWRP 备份）。
3. 在支持 AnyKernel3 的 recovery（TWRP）中刷入；本机 ramdisk 在 `init_boot`，只替换 `boot`
   分区中的内核。
4. 开机后验证：
   - `uname -a` / `cat /proc/version` 应显示 `6.12.23-android16-5-gb2a876903b49-ab14541642-4k`；
   - `zcat /proc/config.gz | grep -E 'KSU|NOMOUNT|SUSFS|MODULE_SIG_PROTECT|JOYSTICK_XPAD'`；
   - FinaSU 管理器可识别内核；NoMount 模块按上游文档加载。
5. 若无法开机：fastboot 刷回备份的 `boot` 分区即可（本构建不触碰 `init_boot` / `vendor_boot`）。

## 7. 只读声明与上游

- 对 `C:\Users\a\Downloads\NX799J_ColorOS_12.20` 全目录只读，不修改任何文件；分析脚本只读
  `boot.img` 并将解析结果写到指定 outdir。
- 上游工作流与脚本：[`muling0721/GKI_FinaSU`](https://github.com/muling0721/GKI_FinaSU)；
  FinaSU：[`LyraVoid/FinaSU`](https://github.com/LyraVoid/FinaSU)；
  NoMount：[`maxsteeel/nomount`](https://github.com/maxsteeel/nomount)；
  AnyKernel3：[`WildKernels/AnyKernel3`](https://github.com/WildKernels/AnyKernel3)。
- 本目录分析文件由 soren-lkm 生成并开源，供 NX799J 移植包维护参考。
