# ReSDW Registry

[ReSDW Launcher](https://github.com/qbhx224/ReSDW-Launcher) 官方在线分发仓库，统一承载 **启动器安装包（APK）**、**SMAPI-Android 核心**、**SDWModFixes 兼容性补丁与共享库**、**Mod 兼容性基线** 及 **异地联机公共中继节点配置**。

本项目采用 **GitHub 单源发版 + 三线路自动同步** 架构，确保中国大陆与海外玩家均能稳定、免登录、高速获取并校验更新：

| 可用线路 | 节点说明 | 清单直链 |
| :--- | :--- | :--- |
| **腾讯 CNB** | 国内直连镜像（自动模式无历史记录时默认优先尝试） | `https://cnb.cool/resdw/resdw-github-sync/-/git/raw/main/registry.json` |
| **Cloudflare R2** | 自有域名全球加速 | `https://resdw.qbhx123.top/registry.json` |
| **GitHub Raw** | 官方源站保底 | `https://raw.githubusercontent.com/qbhx224/resdw-registry/main/registry.json` |

> 启动器自动选线会结合用户手动选择与上次成功线路；无历史记录时按 **CNB → R2 → GitHub** 顺序尝试。`registry.json` 为所有分发包提供完整 **SHA-256** 校验和，启动器在清单包含预期摘要时会强制校验通过后再安装。

---

## 发版方式（维护者说明）

1. 启动器更新：将新版 `resdw-launcher-<版本>.apk` 放入 `launcher/` 并更新 `launcher/meta.json`；
2. SMAPI 核心：将新版 `smapi-core-<版本>.zip` 放入 `smapi/` 并更新 `smapi/meta.json`；
3. 兼容性补丁：将新版 `<插件ID>-<版本>.zip`（或共享库 `SDWModFixes.Shared-<版本>.zip`）放入 `plugins/`，并移除旧版本包；
4. 兼容基线与联机节点：按需更新 `compat/mod-compat.json` 或根目录 `coop-relays.json`；
5. 推送至 `main` 分支后，GitHub Actions（`.github/workflows/sync-mirrors.yml`）会自动运行 `scripts/build_registry.py` 检查核心和共享库版本与插件目录结构、计算文件大小与 SHA-256 并生成 `registry.json`，随后同步至 **Cloudflare R2** 与 **腾讯 CNB**。

---

## 官方免费声明

ReSDW Launcher 官方版本免费提供。下载安装和使用无需购买激活码、付费入群或赞赏解锁。赞赏完全自愿，不影响任何功能。

请认准 [ReSDW 项目主页](https://github.com/qbhx224/ReSDW-Launcher)，警惕冒充官方收费的下载页面和虚假授权。

本项目不含《星露谷物语》原版游戏本体，请自行安装受支持版本的《星露谷物语》原版游戏。

## 开源协议

本仓库的分发脚本、清单规范与配置代码采用 [GNU GPLv3](./LICENSE) 发布。仓库中提供的启动器、SMAPI 核心、兼容性补丁和第三方组件分别遵循其适用的许可证。各组件源码见 [ReSDW Launcher](https://github.com/qbhx224/ReSDW-Launcher)、[SMAPI-Android](https://github.com/qbhx224/SMAPI-Android) 和 [SDWModFixes](https://github.com/qbhx224/SDWModFixes)。

Copyright © 2026 qbhx224 (ReSDW Project). Licensed under GNU GPLv3.
