# PRD: Feed-to-Telegram Watcher

## 1. 产品概述

### 1.1 产品名称

暂定名：Feed-to-Telegram Watcher

### 1.2 产品定位

一个低成本信息流监听 Bot。它通过 RSS/Atom feed 监听指定信息源的更新，并自动将新内容推送到指定 Telegram 频道。

第一阶段重点场景是：

> 通过 RSSHub 或用户自定义 feed URL 监听指定 X/Twitter 账号的新帖，并推送到 Telegram 频道。

### 1.3 核心目标

在不使用官方 X API 的前提下，以可替换、可容错的数据源架构实现：

- 监控指定 X/Twitter 账号的新帖
- 支持用户直接添加任意 RSS/Atom feed
- 定时检查 feed 更新
- 自动去重，避免重复推送
- 将新内容推送到 Telegram 频道
- 支持 RSSHub 多实例 fallback
- 为后续接入第三方 Twitter 数据源、AI 分析、观点蒸馏和认知画像预留扩展空间

### 1.4 MVP 一句话

用户在 Telegram 中配置需要监控的 X 账号或 RSS feed 后，系统定时检测这些 feed 是否出现新内容，一旦发现新增 item，就自动推送到指定 Telegram 频道。

## 2. 背景与问题

用户希望持续关注若干指定 X/Twitter 博主，但不希望频繁手动刷新，也不希望使用成本较高的官方 X API。

RSSHub 可以将 X 用户时间线转换成 RSS feed，但 X/Twitter 对访问限制较多，RSSHub 公共实例和 X 路由存在不稳定风险。因此，产品不能强绑定单一公共 RSSHub 实例，而应采用通用 feed 监听 + 数据源 adapter 的设计。

当前痛点：

- 指定博主的新帖容易错过
- X 官方 API 成本较高
- 公共 RSSHub 实例不一定稳定
- 自建 RSSHub 需要额外维护
- 社媒监听工具往往过重或不可控
- 后续希望对推文做 AI 分析，因此需要先建立稳定的信息流入口

## 3. 目标用户

### 3.1 主要用户

- 需要持续关注特定 X 博主的人
- 投资、AI、加密、科技、创业等领域的信息研究者
- 希望把 X 信息流集中推送到 Telegram 的个人或小团队
- 希望用低成本方式搭建个人信息监控系统的用户

### 3.2 使用环境

- 用户使用 Telegram 频道作为信息接收入口
- 用户能够创建 Telegram Bot，并将 Bot 添加为频道管理员
- 用户接受 RSS 方案存在一定延迟和稳定性波动
- 用户可选择公共 RSSHub、自建 RSSHub 或自定义 feed URL

## 4. 产品范围

### 4.1 MVP 包含

- Telegram Bot 指令管理
- 设置 Telegram 推送频道
- 添加、删除、查看、暂停、恢复 feed 监控
- 支持 X handle 快速添加
- 支持任意 RSS/Atom feed URL 添加
- 支持 RSSHub base URL 配置
- 支持多个 RSSHub base URL fallback
- 定时拉取 RSS/Atom feed
- 解析 feed item
- 判断是否为新内容
- 新内容推送到 Telegram 频道
- 已见内容和已推送内容去重
- 基础运行状态查看
- 简单错误提示和日志记录

### 4.2 MVP 不包含

- 不使用官方 X API
- 不做复杂网页爬虫
- 不保证秒级实时
- 不保证公共 RSSHub 永远可用
- 不做 AI 总结和认知画像
- 不做复杂 Web 后台
- 不做多用户 SaaS 权限体系
- 不做推文事实核查
- 不做图片/视频完整抓取保障

## 5. 数据源策略

### 5.1 设计原则

系统不能写死依赖 `rsshub.app`。所有 feed 来源都必须被标准化为内部 `FeedSource`。

推荐数据链路：

```text
Source Adapter
        ↓
Feed Fetcher
        ↓
Feed Parser / Normalizer
        ↓
Dedup Store
        ↓
Telegram Publisher
```

### 5.2 MVP 支持的数据源

#### X via RSSHub

用户输入 X handle，系统根据 RSSHub 规则生成 feed URL。

RSSHub X 用户时间线路由：

```text
/twitter/user/:id/:routeParams?
```

示例：

```text
https://rsshub.app/twitter/user/sama
```

注意：

- RSSHub X/Twitter 路由通常需要部署实例配置 X 登录凭证
- 公共实例可能限流、缓存、失败或延迟
- 生产使用建议支持自建 RSSHub 或多个实例 fallback

#### Custom RSS/Atom Feed

用户直接提供 feed URL。

示例：

```text
/add_feed ai-news https://example.com/feed.xml
```

该能力用于：

- 避免强绑定 X/RSSHub
- 快速接入其他信息源
- 后续接入 Nitter/XCancel 类 RSS 或第三方服务生成的 feed

### 5.3 后续可扩展的数据源

MVP 不实现，但架构预留：

- ThirdPartyTwitterApiAdapter
- NitterRssAdapter
- XCancelRssAdapter
- BrowserScraperAdapter
- ManualWebhookAdapter

## 6. 核心用户流程

### 6.1 初始化流程

1. 用户通过 BotFather 创建 Telegram Bot。
2. 用户将 Bot 添加到目标 Telegram 频道。
3. 用户将 Bot 设置为频道管理员，并允许发送消息。
4. 用户在私聊或管理群中执行 `/set_channel` 配置推送频道。
5. 用户执行 `/add_x` 添加需要监听的 X 账号，或执行 `/add_feed` 添加自定义 RSS feed。
6. 系统生成或保存 feed URL。
7. 系统首次拉取 feed，只记录已有内容，不推送历史内容。
8. 后续定时检查中发现新 item 后，自动推送到频道。

### 6.2 新内容推送流程

1. 定时任务触发。
2. 系统读取已启用的 feed source。
3. 系统逐个请求 feed URL。
4. 如果该 source 配置了多个候选 URL，则按顺序 fallback。
5. 系统解析 RSS/Atom items。
6. 系统根据 `guid`、`id` 或 `link` 判断是否已见。
7. 若 item 未推送过，则格式化 Telegram 消息。
8. 系统调用 Telegram Bot API 发送消息。
9. 推送成功后，记录该 item 为已推送。
10. 推送失败则记录失败，不标记为已推送，后续可重试。

### 6.3 添加 X 账号流程

用户输入：

```text
/add_x sama
```

系统行为：

- 标准化 handle，去掉 `@`
- 基于 RSSHub base URL 生成候选 feed URL
- 拉取 feed 验证是否至少一个候选 URL 可访问
- 保存 feed source
- 将当前 feed 中已有 item 标记为已见，避免历史刷屏
- 返回添加成功提示

示例回复：

```text
已添加 X 账号 @sama。
首次同步完成，已记录最近 20 条内容，后续只推送新帖。
```

### 6.4 添加自定义 feed 流程

用户输入：

```text
/add_feed ai-news https://example.com/feed.xml
```

系统行为：

- 校验名称唯一
- 校验 URL 格式
- 拉取并解析 feed
- 保存 feed source
- 首次同步只记录已有 item，不推送历史内容

示例回复：

```text
已添加 feed：ai-news。
首次同步完成，后续只推送新增内容。
```

## 7. 功能需求

### 7.1 Telegram Bot 指令

#### `/start`

说明产品用途和可用命令。

#### `/help`

展示命令说明。

#### `/set_channel <chat_id_or_username>`

设置推送频道。

示例：

```text
/set_channel @my_x_watch_channel
```

要求：

- Bot 必须已加入该频道
- Bot 必须有发送消息权限
- 设置成功后发送测试消息或执行权限校验

#### `/add_x <x_handle> [route_params]`

添加 X/Twitter 账号。

示例：

```text
/add_x sama
/add_x naval excludeReplies=1&includeRts=0
```

规则：

- 如果用户没有传 `route_params`，系统使用默认路径：

```text
/twitter/user/{handle}
```

- 如果用户传 `route_params`，系统追加到 RSSHub route：

```text
/twitter/user/{handle}/{route_params}
```

- 系统根据 `RSSHUB_BASE_URLS` 生成多个候选 URL。
- 添加时必须进行 feed 可访问性检查。
- 首次添加时不推送历史内容。

#### `/add_feed <name> <feed_url>`

添加自定义 RSS/Atom feed。

示例：

```text
/add_feed ai-news https://example.com/feed.xml
```

规则：

- `name` 必须唯一
- `feed_url` 必须是 http/https URL
- 添加时必须进行 feed 可访问性检查
- 首次添加时不推送历史内容

#### `/remove <name_or_handle>`

删除监控源。

示例：

```text
/remove sama
/remove ai-news
```

删除后：

- 停止该 source 后续检查
- 保留历史推送记录，避免重新添加后重复刷屏

#### `/list`

查看当前监控列表。

展示字段：

- name 或 handle
- source_type：`x_rsshub` / `custom_feed`
- 状态：启用 / 暂停
- 最近检查时间
- 最近成功时间
- 最近错误摘要
- 当前主 feed URL

#### `/pause <name_or_handle>`

暂停某个 source。

#### `/resume <name_or_handle>`

恢复某个 source。

#### `/status`

查看系统运行状态。

展示：

- 当前频道
- 监控 source 数量
- 启用 source 数量
- 最近一次任务运行时间
- 最近一次错误
- 今日推送数量
- RSSHub base URL 列表

#### `/check <name_or_handle>`

手动触发某个 source 检查。

用途：

- 验证 source 是否可用
- 测试 feed 是否正常
- 调试延迟问题

#### `/test_channel`

向当前配置频道发送测试消息，用于验证 Telegram 权限。

### 7.2 RSS/Atom feed 拉取

系统需要支持从 RSS 中读取：

- `title`
- `link`
- `guid`
- `pubDate`
- `description`

系统需要支持从 Atom 中读取：

- `title`
- `link`
- `id`
- `updated`
- `published`
- `summary`
- `content`

唯一标识优先级：

1. `guid` 或 Atom `id`
2. `link`
3. `title + published_at` hash
4. 内容 hash

### 7.3 RSSHub URL 生成

默认规则：

```text
{RSSHUB_BASE_URL}/twitter/user/{handle}
```

多实例配置：

```text
RSSHUB_BASE_URLS=https://rsshub.app,https://rsshub.isrss.com,https://your-rsshub-domain.com
```

系统行为：

- 添加 X 账号时，为每个 base URL 生成候选 feed URL。
- 检查时优先请求最近成功的 URL。
- 最近成功 URL 失败时，尝试其他候选 URL。
- 若所有候选 URL 均失败，记录 source 错误。

### 7.4 去重机制

系统必须记录已见 item 和已推送 item。

去重依据：

- `source_id`
- `external_id`
- `link`

推荐逻辑：

```text
dedupe_key = sha256(source_id + external_id_or_link)
```

只有当 `dedupe_key` 不存在，或存在但发送状态不是 `sent` 时，才允许进入推送流程。

### 7.5 首次同步规则

首次添加 source 时：

- 拉取 feed
- 记录当前所有 item 为已见
- `send_status` 记为 `seen_only`
- 不发送 Telegram 推送

原因：

- 避免频道被历史内容刷屏

可选扩展：

- 支持 `/add_x sama --push-latest 3`
- 支持 `/add_feed ai-news <url> --push-latest 3`

MVP 暂不实现该扩展。

### 7.6 推送消息格式

X 账号默认格式：

```text
@{handle} 发布新帖

{text}

{link}

发布时间：{published_at}
来源：{source_name}
```

自定义 feed 默认格式：

```text
{source_name} 有新内容

{title}

{link}

发布时间：{published_at}
```

要求：

- 保留原文链接
- 长文本需要截断，避免超过 Telegram 消息长度限制
- HTML 内容需要清洗或转义
- 如果 `description/content` 比 `title` 更完整，可优先使用清洗后的正文

### 7.7 定时任务

默认轮询频率：

```text
每 5 分钟
```

可配置：

```text
POLL_INTERVAL_SECONDS=300
```

账号较多时，建议错峰检查：

- 不要同一秒请求所有 feed
- 每个 source 之间间隔数秒
- 失败 source 可进入短暂冷却

### 7.8 错误处理

#### Feed 请求失败

处理：

- 对多 URL source 尝试 fallback
- 记录错误
- 不影响其他 source 检查
- 下次任务继续尝试

错误类型：

- HTTP 4xx
- HTTP 5xx
- 请求超时
- XML 解析失败
- feed 内容为空

#### Telegram 推送失败

处理：

- 不标记为 `sent`
- 记录错误
- 后续任务可重试

常见原因：

- Bot 未加入频道
- Bot 没有管理员权限
- `chat_id` 配置错误
- 消息内容过长

#### 重试策略

MVP 可采用简单策略：

- Feed 请求失败：下次轮询重试
- Telegram 发送失败：下次轮询重试
- 连续失败超过阈值，在 `/status` 和 `/list` 中展示

## 8. 数据结构

### 8.1 `settings`

保存全局配置。

字段：

- `key`
- `value`
- `updated_at`

示例：

```text
telegram_channel = @my_x_watch_channel
```

### 8.2 `feed_sources`

保存监控源。

字段：

- `id`
- `name`
- `source_type`
- `handle`
- `feed_url`
- `candidate_urls_json`
- `active_url`
- `route_params`
- `enabled`
- `created_at`
- `updated_at`
- `last_checked_at`
- `last_success_at`
- `last_error`

`source_type` 可选值：

- `x_rsshub`
- `custom_feed`

### 8.3 `feed_items`

保存已见或已推送内容。

字段：

- `id`
- `source_id`
- `source_name`
- `external_id`
- `link`
- `dedupe_key`
- `title`
- `content`
- `published_at`
- `first_seen_at`
- `sent_at`
- `send_status`
- `send_error`

`send_status` 可选值：

- `seen_only`
- `pending`
- `sent`
- `failed`

### 8.4 `run_logs`

保存任务运行日志。

字段：

- `id`
- `run_type`
- `started_at`
- `finished_at`
- `status`
- `message`

## 9. 配置项

建议使用环境变量：

```text
TELEGRAM_BOT_TOKEN=
TELEGRAM_DEFAULT_CHANNEL=
RSSHUB_BASE_URLS=https://rsshub.app
POLL_INTERVAL_SECONDS=300
REQUEST_TIMEOUT_SECONDS=20
SOURCE_REQUEST_GAP_SECONDS=2
MAX_MESSAGE_LENGTH=3500
DATABASE_URL=sqlite:///data/bot.db
```

MVP 可使用 SQLite。

## 10. 非功能需求

### 10.1 稳定性

- 单个 source 失败不影响其他 source
- Telegram 推送失败不应误标记为已推送
- 服务重启后不重复推送已发送内容
- RSSHub 主实例失败时可尝试 fallback 实例

### 10.2 可维护性

- 数据源必须抽象成 adapter
- Telegram 推送逻辑和 feed 拉取逻辑分离
- 后续可替换成第三方 Twitter API
- 后续可增加 AI 分析 pipeline

### 10.3 可观测性

系统至少需要记录：

- 每次检查时间
- 每个 source 最近一次成功时间
- 每个 source 最近一次错误
- 今日推送数量
- 当前使用的 active URL

### 10.4 成本控制

- 不使用官方 X API
- 默认支持 RSSHub 公共实例
- 支持切换到自建 RSSHub
- 支持用户直接提供自定义 feed URL

## 11. 推荐系统架构

```text
Telegram 用户指令
        ↓
Telegram Bot Command Handler
        ↓
配置与 Source 管理
        ↓
SQLite 数据库

定时任务 Scheduler
        ↓
Source Adapter
        ↓
Feed Fetcher
        ↓
Feed Parser / Normalizer
        ↓
Dedup Store
        ↓
Telegram Publisher
        ↓
Telegram Channel
```

## 12. 模块划分

### 12.1 Bot Command Handler

负责：

- 接收 Telegram 指令
- 校验参数
- 更新配置
- 返回操作结果

### 12.2 Source Manager

负责：

- 创建 X/RSSHub source
- 创建 custom feed source
- 生成候选 feed URL
- 管理启用、暂停、删除状态

### 12.3 Source Adapter

负责：

- 将 source 转换为可请求的 feed URL 列表
- 维护 active URL
- 支持 fallback

### 12.4 Feed Fetcher

负责：

- 请求 feed URL
- 处理 timeout 和 HTTP 错误
- 返回原始 XML

### 12.5 Feed Parser

负责：

- 解析 RSS/Atom XML
- 提取 item
- 标准化为内部 `FeedItem`

内部结构：

```json
{
  "source_id": 1,
  "source_name": "sama",
  "external_id": "https://x.com/sama/status/123",
  "link": "https://x.com/sama/status/123",
  "title": "tweet text",
  "content": "tweet html or text",
  "published_at": "2026-06-03T10:00:00Z"
}
```

### 12.6 Dedup Service

负责：

- 生成 `dedupe_key`
- 判断 item 是否已见或已推送
- 记录已见和已发送状态

### 12.7 Telegram Publisher

负责：

- 格式化消息
- 清洗 HTML
- 截断超长内容
- 发送到频道
- 返回发送结果

### 12.8 Scheduler

负责：

- 定时触发检查
- 遍历启用 source
- 控制请求间隔
- 记录任务日志

## 13. 关键边界与风险

### 13.1 RSSHub 公共实例不稳定

风险：

- 公共实例可能限流
- 可能无法访问 X
- 可能延迟较高
- 可能缓存时间较长

应对：

- 支持配置多个 RSSHub base URL
- 支持自定义 feed URL
- 支持手动 `/check` 检查
- 后续可自建 RSSHub

### 13.2 X 页面限制导致 feed 失效

风险：

- X 可能限制未登录访问
- RSSHub Twitter 路由可能需要配置 X 登录凭证

应对：

- MVP 接受该风险
- 中期建议自建 RSSHub，并配置专用 X 账号
- 保留第三方数据源 adapter 扩展位

### 13.3 推送延迟

RSS 轮询不是实时流。

MVP 承诺：

- 低成本监控
- 尽量不漏推
- 不承诺秒级实时

### 13.4 内容完整性

RSS item 可能不包含完整媒体信息。

MVP 只保证：

- 文本
- 原文链接
- 发布时间，如果 feed 提供

不保证：

- 图片完整下载
- 视频下载
- 引用推文完整展开

## 14. MVP 验收标准

### 14.1 功能验收

- 可以设置 Telegram 推送频道
- 可以添加至少 3 个 X handle source
- 可以添加至少 1 个自定义 RSS/Atom feed source
- 可以查看监控列表
- 可以暂停和恢复 source
- 首次添加 source 不会推送历史内容
- 新 item 出现后可以被推送到频道
- 已推送内容不会重复推送
- feed 请求失败时不影响其他 source
- Telegram 推送失败时不会错误标记为已推送
- RSSHub 主实例失败时可以尝试 fallback URL

### 14.2 稳定性验收

- 服务重启后不会重复推送历史内容
- 连续运行 24 小时无进程崩溃
- `/status` 可以看到最近运行状态
- 单个 feed 失败时，其他 feed 仍能继续检查

### 14.3 成本验收

- 不调用官方 X API
- 默认可以通过 RSSHub feed 工作
- 支持用户切换 RSSHub 实例
- 支持用户提供非 X 的自定义 feed URL

## 15. 版本规划

### v0.1: 通用 Feed 推送 MVP

- Telegram Bot 指令
- X handle via RSSHub
- 自定义 RSS/Atom feed
- SQLite 去重
- Telegram 频道推送
- 基础状态查看
- 多 RSSHub base URL fallback

### v0.2: 稳定性增强

- 失败重试队列
- 更完整日志
- Docker 部署
- 自建 RSSHub 配置文档
- feed 健康检查

### v0.3: 内容过滤

- RSSHub route params 简化配置
- 只推原创推文
- 排除回复
- 关键词过滤
- 黑名单关键词
- 按 source 设置推送规则

### v0.4: AI 分析

- 新帖中文摘要
- 核心观点提取
- 判断类型识别
- 重要性评分
- Telegram 推送中附带 AI 解读

### v0.5: 认知画像

- 博主长期观点档案
- 主题时间线
- 预测识别与追踪
- 每日/每周报告

## 16. 待确认问题

- Telegram 指令只允许管理员使用，还是任何私聊用户都可用？
- 是否需要支持多个 Telegram 频道？
- 是否需要每个频道配置不同监控 source？
- 默认 RSSHub 实例使用公共实例还是一开始就自建？
- 轮询频率是否接受 5 分钟？
- X source 默认是否排除 replies 和 retweets？
- 是否需要后续接 AI 分析作为 v0.4？

