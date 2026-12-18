# ADR-009：被测系统连接

## 背景

页面上只保留一种接入：名称、系统根地址、账号环境变量、密码环境变量。海关和电气都填这张表。当前登录、建会话、读运行日志仍走 `customs-gateway`。一次 POST 返回 JSON，以及绑定 OpenAI 兼容模型，先不放在这个弹窗里。

连接测试在 API 进程里发请求。正式测评在 worker 里发请求。两边都用 `env://` / `secret://` 解析账号。数据库、页面和仓库只保存变量名。

本机曾经出现过两种失真：HTTP 401 被显示成「地址可以连上」；`compose.override.yaml` 用 `${CUSTOMS_USERNAME:-}` 这种空默认值，只重建 api 时把账号写成空字符串，worker 里仍留着旧值。页面测的是 API，跑任务的是 worker，两边密钥不一致时，绿字和真实运行会互相矛盾。

## 决定

按对方协议选择接法。密钥只放在仓库根目录、已被 git 忽略的 `.env`。api 和 worker 通过同一份 `env_file` 读取，密钥项不写进 `environment:` 的空默认值。改过 `.env` 之后，api 和 worker 一起重建。连接测试和正式运行使用同一条登录或同一条 HTTP 规则，成功标准见下表。

```mermaid
flowchart LR
  envFile[".env（不进 git）"] --> api["API：连接测试"]
  envFile --> worker["worker：正式测评"]
  api --> customs["海关：登录并丢弃令牌"]
  api --> http["外部系统：一次 JSON，只认 2xx"]
  worker --> customs
  worker --> http
```

## 两条接法

「接入外部系统」登记名称、根地址、两个环境变量名。页面把 `127.0.0.1` 和 `localhost` 改写成 `host.docker.internal`，因为 API 和 worker 在容器里。适配器是 `customs-gateway`，执行模式是 `TEST`。发给后台的只有问题文本，标准答案留在数据集里。连接测试对 `{地址}/api/auth/login` 提交账号，拿到令牌才算通过，令牌不回给页面。

电气系统用同一张表填写自己的地址和变量名。它的登录地址如果不是 `/api/auth/login`，或登录成功后不是返回 `token`，这张表现在还对不上，需要按它的接口再改登录路径。

没有 HTTP 地址的内置示例保持 `NOT_APPLICABLE`。页面写「这个系统没有可测试的 HTTP 地址。」这不是失败。

## 怎样算连上

| 对象 | 通过 | 失败 |
|---|---|---|
| 海关后台 | `POST /api/auth/login` 返回 2xx，且 JSON 里有非空 `token`。令牌只用于判断，不回给页面，不写日志，不入库 | 缺环境变量、401/403、没有令牌、超时、5xx |
| 普通 HTTP | 配置的地址返回 2xx。不跟随重定向 | 401/403、其它非 2xx、超时、缺已填写的鉴权变量 |
| 无地址的适配器 | 不适用 | — |

401 和 403 一律是失败。连接测试不建海关会话，不发送用例，不把黄金答案带出去。

## 安全

- 数据库里的目标配置只存 `env://变量名` 或 `secret://名称`。密码、令牌、完整 Authorization 不进 TargetVersion、接口响应、Trace、异常和 `HANDOFF.md`。
- 全局主机允许列表是上界。版本里的 `allowed_hosts` 只能收窄。
- 私网地址要同时打开全局 `EVALHUB_ALLOW_PRIVATE_TARGETS` 和该版本的 `allow_private_networks`。任一层单独打开都不够。
- URL 不允许带用户名或密码。连接测试不跟随重定向，避免跳到允许列表之外。
- `.env` 和 `compose.override.yaml` 不提交。日志和错误只点出变量名，例如 `CUSTOMS_USERNAME`。

## 稳定

api 和 worker 必须看见同一组变量。本地做法：

```yaml
# compose.override.yaml 里 api 与 worker 都这样写
env_file:
  - .env
```

`CUSTOMS_USERNAME` 和 `CUSTOMS_PASSWORD` 从 `environment:` 里拿掉。留在 `environment:` 里并写成 `${CUSTOMS_USERNAME:-}` 时，当前 shell 没有这个变量就会把容器里的值盖成空字符串，只重建其中一个服务就会和另一个分叉。

`.env` 改完后执行：

```bash
docker compose up -d --no-build --no-deps api worker
```

`docker compose restart` 不会重新读取 `.env`。只重建 api、不重建 worker，页面测试和正式运行仍会各看各的账号。

允许列表里要有 `host.docker.internal`。海关后台要在宿主机 `8888` 上可访问。连接测试超时 10 秒，鉴权失败不重试，避免把一次错误密码打成多次锁定。

在探针还留在 API 进程的阶段，绿色结果表示 API 能登录。正式跑通还要求 worker 读到同一份 `.env`。所以上面的一起重建是连接稳定的条件。以后若把探针改到 worker，绿色结果就直接代表执行进程。

## 本机海关

被测系统「海关智能体」已经登记，地址是 `http://host.docker.internal:8888`，变量名是 `CUSTOMS_USERNAME` 和 `CUSTOMS_PASSWORD`。

在仓库根目录写 `.env`，两行变量使用海关后台已经接受的账号。文件保存后，按上一节把 api 和 worker 一起重建。然后在被测系统页点「连接测试」。通过时这一行是「账号已登录，HTTP 200。」

2026-12-15 已把海关默认管理员写入 git 忽略的 `.env`，`compose.override.yaml` 改为 `env_file`。api 已按这份文件重建。页面「连接测试」返回「海关账号已登录，HTTP 200。」worker 容器当时仍在运行，里面本来就有同一组变量。

## 影响

- 连接测试的成功标准已经按本决定实现：海关要有令牌，普通 HTTP 只认 2xx，无地址为不适用。
- 本机 `compose.override.yaml` 已改为 `env_file: .env`，密钥项不再使用空默认值。该文件不提交。
- 不把探针改到 worker，也不进入 Phase 5。
