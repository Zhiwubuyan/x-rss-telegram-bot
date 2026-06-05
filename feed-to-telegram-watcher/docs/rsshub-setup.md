# RSSHub 自建指南（X/Twitter 路由）

## 为什么要自建

公共 RSSHub 实例（rsshub.app 等）的 X/Twitter 路由在 2026 年已基本全部失效（403/404/503）。要稳定监听 X 账号，必须自建 RSSHub 并配置 X 登录凭证。

## 第一步：安装 RSSHub

```bash
git clone https://github.com/DIYgod/RSSHub.git
cd RSSHub
pnpm install
pnpm build
```

## 第二步：获取 X 的 auth_token

1. 用浏览器（Chrome/Edge/Firefox）打开 https://x.com
2. 登录你的 X 账号（**建议用小号，不要用主号**）
3. 按 F12 打开开发者工具
4. 切到 **Application**（应用程序）标签
5. 左侧找到 **Cookies** → **https://x.com**
6. 在右侧列表中找到 `auth_token`
7. 复制它的 **Value**（一长串十六进制字符）

注意：
- 只需要 `auth_token` 这一个值
- 这个 token 有有效期，过期后需要重新登录获取

## 第三步：启动 RSSHub

```bash
cd RSSHub
TWITTER_AUTH_TOKEN=你的auth_token值 pnpm start
```

RSSHub 默认运行在 `http://localhost:1200`。

## 第四步：验证

浏览器或终端访问：

```bash
curl http://localhost:1200/twitter/user/elonmusk
```

- 看到 XML 内容且有 `<item>` → 成功
- 看到 403 或错误页面 → cookie 无效或已过期

## 第五步：配置 feed-to-telegram-watcher

编辑项目的 `.env`：

```text
RSSHUB_BASE_URLS=http://localhost:1200,https://rsshub.app
```

优先用自建实例，公共实例作为 fallback。

## 后台运行

使用 tmux 保持 RSSHub 持续运行：

```bash
tmux new-session -d -s rsshub "cd /path/to/RSSHub && TWITTER_AUTH_TOKEN=你的token pnpm start"
```

管理：

```bash
tmux attach -t rsshub   # 查看日志（Ctrl+B 再按 D 脱离）
tmux kill -t rsshub     # 停止
```

## 维护：Cookie 过期怎么办

症状：`/check` 命令报错，或 `/list` 显示 last_error。

处理：
1. 浏览器重新登录 x.com
2. 重新复制 `auth_token`
3. 重启 RSSHub：

```bash
tmux kill -t rsshub
tmux new-session -d -s rsshub "cd /path/to/RSSHub && TWITTER_AUTH_TOKEN=新token pnpm start"
```

## 维护：监控 Cookie 是否失效

可以在 crontab 里加一个简单检查：

```bash
# 每小时检查一次
0 * * * * curl -sf http://localhost:1200/twitter/user/elonmusk > /dev/null || echo "RSSHub Twitter route failed"
```

或者靠 Bot 的 `/status` 命令定期查看 last_error。
