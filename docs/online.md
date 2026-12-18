# 联机中继怎么开（公网）

> **现在默认不需要自己部署任何东西。** 网页版构建时若没有配 `CC_RELAY_URL`，默认地址是
> `wss://broker.emqx.io:8084/mqtt`——`web/cc_net.js` 见到 `/mqtt` 结尾的地址就切到内置的
> MQTT 3.1.1 客户端，直接借用公共 MQTT broker 转发，房间码仍是 6 位，协议与自建中继完全一致。
> 公共 broker 免费、无需账号，缺点是**依赖第三方可用性**、消息不加密到主题级、高峰可能限流；
> 想要独占稳定就用下面自建的方案。

网页版《碳链》的联机不靠中心服务器存数据，只靠一个**很小的 WebSocket 中继**把两个玩家的消息互相转发。
中继就是仓库里的 `server/relay.py`（纯标准库，单文件，没依赖）。

大厅里有「服务器地址」输入框，把中继的 `wss://…` 地址填进去，双方都填同一个地址，就能建房、加入。

> 为什么要 `wss://` 而不是 `ws://`：网页版是 https 页面，浏览器会拦掉非加密的 `ws://`。
> 手机访问线上页面时，`ws://127.0.0.1:8765` 指的是**手机自己**，所以默认地址永远连不上——这不是"没人建房"，是地址不可达。

## 方案一：Render 免费实例（推荐，一次配置长期可用）

1. 打开 <https://render.com>，用 GitHub 账号登录（不用绑卡选免费档）。
2. 右上 `New +` → `Blueprint` → 选择仓库 `xxypvz/Carbon-Chain`（仓库里已经有 `render.yaml`）。
3. 点 `Apply`，等 1~2 分钟部署完，拿到地址形如
   `https://carbon-chain-relay-xxxx.onrender.com`。
4. 把协议换成 WebSocket 再进大厅填：
   `wss://carbon-chain-relay-xxxx.onrender.com`
5. 在 GitHub 仓库 `Settings → Secrets and variables → Actions → Variables` 里新增
   `CC_RELAY_URL = wss://carbon-chain-relay-xxxx.onrender.com`，
   重新跑一次 Pages 工作流，线上页面就会默认用这个地址，玩家不用手填。

免费档注意事项：15 分钟没人访问会休眠，第一个连的人要等 30 秒左右唤醒；
房间数据只在内存里，实例重启就没了（对"开一局就散"的用法够用）。

## 方案二：自己的电脑 + 隧道（临时试用）

电脑上跑中继和一个隧道，就能把本机 8765 暴露成公网 `https://…`，页面里填对应的 `wss://…`。

```powershell
# 1) 起中继（Windows，仓库根目录）
.\.venv\Scripts\python.exe server\relay.py

# 2) 另开一个窗口起隧道（cloudflared 需先下载到本机）
cloudflared tunnel --url http://127.0.0.1:8765
# 输出里有一行 https://xxxx.trycloudflare.com，把它改成 wss://xxxx.trycloudflare.com 填进大厅
```

隧道地址每次重启都会变，电脑关机/休眠就断，适合自己两个人临时试一局。

## 方案三：任意 VPS / 云主机

```bash
python3 server/relay.py                 # 默认监听 0.0.0.0:8765
PORT=8080 python3 server/relay.py       # 也可以换端口
curl http://127.0.0.1:8765/health       # 返回 ok 表示活着
```

再在前面挂 Nginx / Caddy 做 TLS（`wss://`），或直接用支持 WebSocket 的云托管（Render、Fly、Railway、Zeabur 等）。

## 自检清单

- 浏览器直接打开 `https://<你的中继>/health`，应显示 `ok`。
- 大厅状态行应显示「已连接」；显示「无法连接到中继服务器」就是地址拼错、协议写成 `https://` 或隧道没起来。
- 房主点「创建房间」后左侧出现 6 位房间码，点码旁的复制热区会写入剪贴板。
- 加入方输入同一房间码 →「加入房间」，房主端会提示有人加入，随后房主点「开始对局」。
