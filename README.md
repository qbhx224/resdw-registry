# ReSDW Registry

[ReSDW Launcher](https://github.com/qbhx224) 官方 **SMAPI-Android 核心** 与 **SDWModFixes 手机端兼容补丁** 在线分发仓库。

本项目采用 **GitHub 单源发版 + 三线路自动同步** 架构，确保中国大陆与海外玩家均能稳定、免登录、高速获取并校验更新：

| 优先级 | 线路 | 清单直链 |
| :--- | :--- | :--- |
| **1（主源）** | Cloudflare R2（自有域名加速） | `https://resdw.qbhx123.top/registry.json` |
| **2（大陆直连）** | 腾讯 CNB（国内镜像） | `https://cnb.cool/resdw/resdw-github-sync/-/git/raw/main/registry.json` |
| **3（官方保底）** | GitHub Raw | `https://raw.githubusercontent.com/qbhx224/resdw-registry/main/registry.json` |

> 所有分发包均在 `registry.json` 中提供完整 **SHA-256** 校验和，启动器下载后强制校验通过才会解压安装。

---

## 发版方式（维护者说明）

1. 将新版本的 `smapi-core-<版本>.zip` 放入 `smapi/` 目录（按需更新 `smapi/meta.json`）；
2. 将新版本的单个插件包 `<插件ID>-<版本>.zip`（或共享库 `SDWModFixes.Shared-<版本>.zip`）放入 `plugins/` 目录，并移除旧版本包；
3. 推送至 `main` 分支后，GitHub Actions（`.github/workflows/sync-mirrors.yml`）会自动：
   - 扫描 `smapi/` 与 `plugins/` 并读取各插件内嵌的 `info.json`，计算 SHA-256 与文件大小，更新 `registry.json`；
   - 自动同步至 **Cloudflare R2**（`resdw.qbhx123.top`）与 **腾讯 CNB**（`resdw/resdw-github-sync`）。

---

## 开源协议与非商业分发声明（License & Notice）

- **开源协议**：本仓库中的脚本、清单规范与配置代码均基于 **GNU General Public License v3.0（GPLv3）** 开源，完整条款见 [LICENSE](./LICENSE)。
  - 任何个人或组织如修改、引用、二次打包或再分发本项目内容，**必须同样遵循 GNU GPLv3 开源，并完整保留原作者（qbhx224 / ReSDW）版权声明与原始仓库链接**。
- **非商业分发声明（重要）**：
  - 本仓库分发的 SMAPI-Android 移植构建产物与 SDWModFixes 兼容插件**仅供《星露谷物语》正版玩家免费、个人、非商业学习与游玩使用**。
  - **严禁任何形式的倒卖、付费群搬运、去署名改名套壳、付费整合包捆绑售卖或商业化分发**。
  - 本项目不包含任何《星露谷物语》游戏本体文件，请支持并安装官方正版游戏。

Copyright © 2026 qbhx224 (ReSDW Project). Licensed under GNU GPLv3.
