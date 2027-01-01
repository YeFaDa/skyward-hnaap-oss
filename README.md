# Skyward Recovery — HONOR WIN (AAP-AN00 / HNAAP) 适配源码

本仓库包含将开源 Rust Recovery **[kirklin/skyward](https://github.com/kirklin/skyward)** 移植到 **荣耀 WIN (`AAP-AN00` / `HNAAP`，骁龙 8 至尊版 Gen 5 / SM8850 `canoe`，MagicOS 10 / Android 16)** 所需的全部开源改动、设备配置与打包脚本。

> **免责声明与版权说明**：本仓库仅包含纯源码补丁、配置文件和构建脚本，**不包含**任何荣耀原厂镜像、高通专有固件、字体文件或第三方 recovery 二进制。编译时需由用户自行提供对应文件。

## 上游基线

- 上游项目：`kirklin/skyward` `v0.6.1`
- 上游基线提交：`99785c206255ca791ecbda7babbb6be8f42b0d2b`

## 适配内容概览（`patches/skyward-hnaap.patch`）

- **设备配置**（`devices/hnaap.toml`）：显示参数（1272×2800 @ 560 dpi、6.83"、圆角 140 px）、震动马达（`FF_CONSTANT`）、WLAN（`qca_cld3_peach_v2`）、CPU `init.kernel.post_boot.sh`（切 WALT 防待机发热）、`teecd`、`vendor.gatekeeper.is_security_level_spu=0`、EFS 与安全数据跳过列表。
- **硬件与系统兼容**：
  - 触摸：兼容荣耀单 slot `input_mt_wrapper`（`EVIOCGMTSLOTS` 返回 `EINVAL` 回退 `EVIOCGABS`，通过 `BTN_TOUCH` 判定抬手）。
  - 背光：兼容初始 `brightness = -1` 以及无 DT `normal_max` 属性的面板。
  - 震动：新增 `FF_CONSTANT` + `FF_GAIN` 路径与带单位（`176 Hz`）共振频率解析。
  - BCB / 语言：兼容荣耀不含首行 `recovery\n` 的 misc 参数格式；支持 `[device] default_locale`。
  - 挂载 / 电源：fstab 多条目顺序回退并剥离 EROFS `context=` 选项；充电状态容忍 `TimedOut`。
  - 动态系统版本：从 `system/magic/base/prop/local.prop` 与 `product_h/etc/prop/local.prop` 动态拼接 `MagicOS <version>`（零硬编码）。
- **解密与无线**：
  - 仅在内存剥离 keystore2 硬件 key blob 的 `pKMblob\0` 8 字节头，不写回磁盘。
  - VINTF framework manifest 补齐 `<version>`。
  - `skyward-modules` 支持 Android 16 GKI `system_dlkm/lib/modules/<release>/` 嵌套目录探测（加载 `rfkill.ko`）。
  - 荣耀魔改 `wpa_supplicant` 在 `/data` 未挂载时于内存 `/data` 预建 `/data/vendor/wifi/wpa`，绝不触碰已挂载的真实 `/data`。
- **干净卸载与打包**：
  - 重启前依次 flush `/metadata` 设置、停止 MTP / 终端 / WLAN / 监督服务、释放 `/data` 与 dm、卸载 `/firmware`、`/vendor/firmware_mnt`、`/mnt/vendor/persist`、逻辑分区及 `/metadata` 后再 `sync` 与 `powerctl`。
  - `skyward-pack` 支持 `SKYWARD_RAMDISK_LZ4`、`SKYWARD_SKIP_MTP_RC`、`SKYWARD_GRAFT_STOCK_VBMETA`（原样移植原厂 `recovery` 官方 vbmeta/footer）、`SKYWARD_TRIM_STOCK`、`SKYWARD_PERMISSIVE_RECOVERY`。

## 目录结构

```text
.
├── LICENSE                     # AGPL-3.0-or-later（继承自上游）
├── README.md
├── devices/
│   └── hnaap.toml              # 设备配置（已包含在补丁中，单独放一份便于查阅）
├── patches/
│   └── skyward-hnaap.patch     # 基于 kirklin/skyward 99785c2 的完整累积补丁
├── scripts/
│   ├── build.sh                # 一键编译打包脚本
│   └── prepare-ofox-base.py    # 裁剪 OrangeFox ramdisk 底包脚本
└── shell.nix                   # NixOS FHS 构建环境（可选）
```

## 构建步骤

1. 拉取上游源码并应用补丁：

```bash
git clone https://github.com/kirklin/skyward.git
cd skyward
git checkout 99785c206255ca791ecbda7babbb6be8f42b0d2b
git apply /path/to/patches/skyward-hnaap.patch
```

2. 准备环境（Rust + `aarch64-linux-android` target + `cargo-ndk` + Android NDK r29+ + `lz4` + `python3`；NixOS 可直接使用 `nix-shell shell.nix`）。

3. 执行构建（需自备当前槽位原厂 `recovery.img`、OrangeFox 底包镜像以及中文字体，例如从原厂 recovery 提取的 `HYQiHei-55J.ttf`）：

```bash
chmod +x scripts/build.sh
ANDROID_NDK_HOME=/path/to/android-ndk-r29 \
SKYWARD_DIR=/path/to/skyward \
STOCK_RECOVERY=/path/to/stock_recovery.img \
OFOX_IMAGE=/path/to/orangefox.img \
FONT_FILE=/path/to/HYQiHei-55J.ttf \
OUT_IMAGE=./skyward-hnaap.img \
./scripts/build.sh
```

## 开源协议

本项目基于 `kirklin/skyward` 修改，遵循 **[GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)](LICENSE)**。
