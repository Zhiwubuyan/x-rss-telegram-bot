# X-RSS-Telegram-Bot

一个低成本的 X/Twitter 监控系统，通过 RSSHub 将推文转换为 RSS feed，再由 Telegram Bot 自动推送到频道。

## 项目结构

```
outputs/
├── feed-to-telegram-watcher/  # Telegram Bot 主程序
│   ├── feed_to_telegram/      # 源代码
│   ├── tests/                 # 测试文件
│   ├── docs/                  # 文档
│   ├── README.md              # Bot 详细文档
│   └── pyproject.toml         # Python 项目配置
├── RSSHub/                    # RSSHub 实例（用于抓取 X/Twitter）
│   ├── lib/                   # 源代码
│   ├── node_modules/          # 依赖（已安装）
│   └── package.json           # Node.js 项目配置
└── x-rss-telegram-bot-prd.md  # 产品需求文档
```

## 快速开始

### 1. 部署 RSSHub

RSSHub 负责将 X/Twitter 转换为 RSS feed。

```bash
cd RSSHub
pnpm install
pnpm build
TWITTER_AUTH_TOKEN=你的auth_token pnpm start
```

**获取 `auth_token`：**
1. 浏览器登录 x.com
2. F12 → Application → Cookies
3. 复制 `auth_token` 的值
4. 建议使用 X 小号

**验证 RSSHub：**
```bash
curl http://localhost:1200/twitter/user/elonmusk
```

返回 XML 且有 `<item>` 即成功。

详细步骤见 [RSSHub 文档](https://docs.rsshub.app/deploy/)。

### 2. 部署 Telegram Bot

Bot 负责监控 RSS feed 并推送到 Telegram 频道。

```bash
cd feed-to-telegram-watcher

# 安装依赖
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入以下配置：
# TELEGRAM_BOT_TOKEN=你的 BotFather token
# TELEGRAM_DEFAULT_CHANNEL=@your_channel
# RSSHUB_BASE_URLS=http://localhost:1200,https://rsshub.app

# 启动 Bot
python -m feed_to_telegram.main bot
```

详细步骤见 [Bot 文档](feed-to-telegram-watcher/README.md)。

### 3. Telegram 配置

1. 用 BotFather 创建 Bot
2. 将 Bot 加入目标频道
3. 将 Bot 设置为频道管理员，并允许发送消息
4. 私聊 Bot：

```text
/set_channel @your_channel
/test_channel
/add_x elonmusk 技术
/add_x sama 投资
/list
```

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

## 后台运行

使用 tmux 让进程在后台运行：

```bash
# RSSHub
tmux new-session -d -s rsshub "cd /path/to/RSSHub && TWITTER_AUTH_TOKEN=你的token pnpm start"

# Bot
tmux new-session -d -s bot "cd /path/to/feed-to-telegram-watcher && source .venv/bin/activate && python -m feed_to_telegram.main bot"
```

管理：
```bash
tmux ls                 # 查看会话
tmux attach -t rsshub   # 进入 RSSHub
tmux attach -t bot      # 进入 Bot
tmux kill -t rsshub     # 停止 RSSHub
```

## 技术栈

- **RSSHub**：Node.js + TypeScript，将 X/Twitter 转换为 RSS feed
- **Telegram Bot**：Python + python-telegram-bot，监控 RSS 并推送消息
- **Telegraph**：生成即时预览页面
- **SQLite**：数据存储和去重

## 注意事项

- X 的 `auth_token` 会过期，过期后需重新登录获取并重启 RSSHub
- 关闭终端前确保 tmux 会话仍在运行（`tmux ls`）
- 单个 feed source 失败不影响其他 source 的检查
- 轮询间隔默认 5 分钟，可在 `.env` 中通过 `POLL_INTERVAL_SECONDS` 调整

## 许可证

MIT License
