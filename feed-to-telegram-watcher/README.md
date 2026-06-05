# Feed-to-Telegram Watcher

一个低成本 RSS/Atom 监听 Bot。它可以通过 RSSHub 监听指定 X/Twitter 账号，也可以监听任意 RSS/Atom feed，并把新增内容推送到 Telegram 频道。

## 功能

- `/add_x <handle> [route_params]`：通过 RSSHub 添加 X 账号
- `/add_feed <name> <feed_url>`：添加自定义 RSS/Atom feed
- `/set_channel <channel>`：设置 Telegram 推送频道
- `/test_channel`：测试频道权限
- `/list`：查看监控列表
- `/pause`、`/resume`、`/remove`：管理 source
- `/check <source>`：手动检查
- `/status`：查看运行状态
- SQLite 去重，首次添加只记录历史内容，不推送
- 多 RSSHub base URL fallback
- FxTwitter 风格消息格式，支持链接预览
- 自动生成 Telegraph 即时预览页面

## 消息格式

当监控到新推文时，Bot 会推送 FxTwitter 风格的消息到 Telegram 频道：

```
[source.name]

https://fxtwitter.com/{handle}/status/{id}  ← 链接预览卡片

┌─────────────────────────────────────┐
│ FxTwitter                           │
│ [推主昵称] (@handle)                │
│                                     │
│ [推文内容]                          │
└─────────────────────────────────────┘
```

**格式说明：**
- **第一行**：分类标题（加粗），使用添加源时设置的名称
- **第二行**：FxTwitter 链接（Telegram 会自动生成链接预览卡片）
- **第三行**：引用框，包含 FxTwitter 标识、作者信息和推文内容
- **图片**：如果有图片，会作为主图发送

**Telegraph 即时预览页面：**
- AI 摘要（自动提取推文前 1-2 句）
- 媒体图片（上传到 Telegraph 图床）
- 作者信息板块（头像、名称）

## 快速开始

### 1. 安装依赖

**Linux / WSL2：**

```bash
sudo apt install -y python3.12-venv tmux
cd feed-to-telegram-watcher
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

**Windows PowerShell：**

```powershell
cd feed-to-telegram-watcher
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

### 2. 部署 RSSHub（监听 X/Twitter 必需）

公共 RSSHub 实例的 X/Twitter 路由已基本不可用，需要自建并配置 X 登录凭证。

```bash
cd /path/to/RSSHub
pnpm install
pnpm build
TWITTER_AUTH_TOKEN=你的auth_token pnpm start
```

获取 `auth_token`：浏览器登录 x.com → F12 → Application → Cookies → 复制 `auth_token` 的值。建议使用 X 小号。

验证 RSSHub 是否正常：

```bash
curl http://localhost:1200/twitter/user/elonmusk
```

返回 XML 且有 `<item>` 即成功。

详细步骤见 [docs/rsshub-setup.md](docs/rsshub-setup.md)。

### 3. 配置 `.env`

```text
TELEGRAM_BOT_TOKEN=你的 BotFather token
TELEGRAM_DEFAULT_CHANNEL=@your_channel
RSSHUB_BASE_URLS=http://localhost:1200,https://rsshub.app
POLL_INTERVAL_SECONDS=300
DATABASE_URL=sqlite:///绝对路径/data/bot.db
```

- `RSSHUB_BASE_URLS`：优先用自建实例，公共实例作为 fallback
- `DATABASE_URL`：WSL2 下建议使用绝对路径，如 `sqlite:////mnt/d/.../data/bot.db`

### 4. 启动

```bash
python -m feed_to_telegram.main bot
```

## Telegram 配置

1. 用 BotFather 创建 Bot。
2. 将 Bot 加入目标频道。
3. 将 Bot 设置为频道管理员，并允许发送消息。
4. 私聊 Bot：

```text
/set_channel @your_channel
/test_channel
/add_x sama 投资
/add_feed python https://blog.python.org/feeds/posts/default?alt=rss
/list
```

**说明：**
- `/add_x sama 技术`：添加 X 账号 @sama，分类名称为"技术"
- 分类名称会显示在推送消息的标题中
- 推送消息使用 FxTwitter 风格格式，包含链接预览

## 后台运行（tmux）

服务需要持续运行才能自动检查和推送。使用 tmux 可以让进程在后台运行，关掉终端也不影响。

```bash
# RSSHub
tmux new-session -d -s rsshub "cd /path/to/RSSHub && TWITTER_AUTH_TOKEN=你的token pnpm start"

# Bot
tmux new-session -d -s bot "cd /path/to/feed-to-telegram-watcher && source .venv/bin/activate && python -m feed_to_telegram.main bot"
```

管理：

```bash
tmux ls                 # 查看会话
tmux attach -t rsshub   # 进入 RSSHub（Ctrl+B 再按 D 脱离）
tmux attach -t bot      # 进入 Bot
tmux kill -t rsshub     # 停止 RSSHub
```

重启电脑后需要重新执行上面的启动命令。

## 命令行手动检查

```bash
python -m feed_to_telegram.main run-once
python -m feed_to_telegram.main run-once --source sama
```

## 数据

默认 SQLite 数据库位于 `data/bot.db`。

首次添加 source 时，系统会把 feed 当前 item 标记为 `seen_only`，避免历史内容刷屏。只有后续出现的新 item 才会被推送。

## 注意事项

- X 的 `auth_token` 会过期，过期后需重新登录获取并重启 RSSHub
- 关闭终端前确保 tmux 会话仍在运行（`tmux ls`）
- 单个 feed source 失败不影响其他 source 的检查
- 轮询间隔默认 5 分钟，可在 `.env` 中通过 `POLL_INTERVAL_SECONDS` 调整
