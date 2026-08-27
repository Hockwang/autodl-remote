# autodl-remote — AutoDL 实例遥控 CLI

零依赖（纯 stdlib，一个 `.py` 文件），从终端 / AI coding agent 开关机、选机、**克隆**
AutoDL 实例，免手点网页。

## 为什么又一个 autodl CLI

已有的第三方工具大多包官方「容器实例 Pro API」（开发者 Token）——稳，但那套
**管不了你在网页上手动租的机器**，而那恰恰是多数人的用法。少数能管控制台实例的工具
靠 Playwright 驱动浏览器，重且随 UI 改版而碎。这份的取舍：

- **两套后端都给**：`pro`（官方 Token）+ `web`（控制台 JWT），一个 CLI 管两个池；
- **`web` 走直接 HTTP**，不开浏览器、不装 Playwright，零第三方依赖；
- **支持克隆实例**（把配好环境的机器整份复制，含数据盘）——官方 Pro API 无此能力，
  据我所知其它第三方工具也都没有；
- 危险操作有闸（`release` 必须 `--yes`）。

## 凭证（绝不进本仓，放 `~/key/autodl.env`）

```
AUTODL_TOKEN=<开发者Token>      # 控制台→账号→设置→开发者Token；长效无过期
AUTODL_WEB_JWT=<登录JWT>        # 可选，控制台实例才需要；约 60 天过期
```

## 两套后端（认证域 + 可管实例池都不同）

| 后端 | base | 管哪些实例 | 凭证 |
|---|---|---|---|
| `pro` | api.autodl.com | **仅** Pro API 创建的实例 | 开发者 Token（长效） |
| `web` | www.autodl.com | 网页控制台手动租的实例（多数人是这种） | 登录 JWT（会过期） |

⚠️ 网页手动租的机器**不在 Pro 池**（`pro list` 看不到、`pro status` 报 RecordNotFound）。
今后想全自动开关的机器，用 Pro API 起（或用 `web` 后端管现有机器）。

## 常用

```bash
python3 autodl.py stock                 # GPU 现货（默认西北B区 westDC2）
python3 autodl.py pro list
python3 autodl.py pro power-on  <uuid>
python3 autodl.py pro power-off <uuid>
python3 autodl.py web list              # 控制台池（网页手动租的机器在这）
python3 autodl.py web power-off <uuid>
python3 autodl.py web power-on  <uuid> [--no-gpu]   # --no-gpu=无卡模式,只取数据
python3 autodl.py pro release <uuid> --yes          # 销毁,不可逆(有闸)
```

## 克隆实例（`web` 后端专有）

把一台已配好环境的实例整份复制成新实例（含数据盘），省去重装。

```bash
python3 autodl.py web machines --gpu "RTX PRO 6000"   # 先看目标机有没有空闲卡
python3 autodl.py web clone <源uuid> [--machine-id <目标机>] [--name <新名>]
```

默认克隆到**源同宿主机**（拷贝最快）并复制数据盘、扩容跟源一致。同宿主机若报
「扩容超过最大容量限制」，说明那台机的磁盘扩容额度已满，用 `--machine-id`
换一台（同区最好，跨区拷贝慢）。源实例在拷贝期间显示 `shutdown_cloning`。

## web 后端登录 JWT 取法（一次性）

1. 浏览器登录 `https://www.autodl.com/console/instance/list`
2. F12 控制台运行： `copy('AUTODL_WEB_JWT=' + localStorage.token)`
3. 粘进 `~/key/autodl.env` 新起一行

## 安全

- 凭证只从环境变量或 `~/key/autodl.env`（仓外）读，任何情况下不写进工作树、不打印。
- `web status` 的实例记录里带 **SSH root 明文密码**和 `jupyter_token`，**默认打码**。
  要看加 `--show-secrets`——加之前先确认你的终端输出不会进日志、issue，或 AI agent
  的会话记录（这些地方一旦外泄，别人就能直接 SSH 进你的机器）。
- 万一密码已经泄出去：在 AutoDL 面板重置实例密码即可。

## 已知边界

- Pro API 开机仅有卡模式（`payload=gpu`），无卡模式仅 web 后端支持。
- 官方 Pro API **没有克隆能力**（公开的 9 个端点里没有），所以 `clone` 只在 `web` 后端。
- 若你用 AI coding agent 驱动：让它在浏览器页面内 fetch 去开关机，可能被 agent 的
  安全策略当成「改基础设施」拦下；本 CLI 走终端 urllib，不受此限。

## ⚠️ 关于 `web` 后端

`web` 子命令调的是 AutoDL **网页控制台自用的内部接口**（端点与请求体逆向自控制台
前端 bundle），不是官方对外文档化的 API：

- 平台改版可能随时失效，本工具不保证可用性；
- 它做的都是你在网页上点得到的操作（列表/开关机/选机/克隆），没有绕过任何限制或计费；
- 是否使用请自行判断是否符合 AutoDL 的服务条款。要稳定性优先就用 `pro` 后端。
