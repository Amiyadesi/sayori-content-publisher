# Sayori Content Publisher

## 本机工作台 · 内容分发矩阵

Windows 解压到可写文件夹后双击 `Start.cmd`，macOS / Linux 运行 `sh start.command`。需要 Python 3.10+ 和标准库 SQLite。启动即进入分发矩阵，保留终端窗口即可。无须配置平台账号、模型或 n8n

1. **记下已做的内容**　点「记录内容」，选视频或文章，贴已发布链接。仍在制作时把状态改成「制作中」
2. **只勾想做的版本**　可以选英文视频、配套图文或其他平台。保留单篇就点「先保持现状」。点项目看还差几个平台，选「更多」可关联已录入的项目
3. **下次从待办继续**　点「视频英化」「图文互转」或「多平台同步」直接查看。按筛选复制给 Muse，或者在详情里用「生成平台稿」建立本机草稿。矩阵不会投稿

首次打开仓库版时，「数据与备份」可移除示例。个人素材和运行数据不在仓库。直接打开 `matrix/index.html` 可试用浏览器存储模式，完整功能请用启动脚本

[矩阵与备份](docs/matrix.md) · [剪映和片场手记](docs/studio.md) · [数据采集](docs/sources.md) · [草稿与 AI](docs/drafting.md) · [本地字幕](docs/transcription.md) · [可选发布](docs/local-channels.md)

### Local checks

```sh
python -B -m unittest discover -s tests
node --test tests/matrix.test.cjs
node test-template.mjs
```

Python runs the studio. Node 22+ is only needed for the JavaScript checks. The original n8n workflow is independent and disabled by default. The bundled icons are covered by [their own notices](matrix/LUCIDE-LICENSE.txt).

## Original n8n template


Personal, self-hosted content publishing workflow built with n8n.

It turns creator-owned source material into separate, platform-specific drafts. Every Reddit target is selected manually, receives its own draft, and must be reviewed and explicitly approved before submission.

## Reddit purpose

This project is intended for one creator account, `u/Amiya_desi`, at low volume: normally a few manually approved posts per week.

It does not:

- discover or target subreddits automatically;
- mass-post or automatically cross-post;
- automate comments, votes, messages, follows, or engagement;
- scrape or bulk-collect Reddit content;
- resell Reddit data or use it for AI/ML training;
- provide posting access to other users.

Intended communities include `r/godot`, `r/IndieDev`, and `r/gamedev`, only when the specific post fits the community rules.

## Flow

```text
Authenticated form/manual trigger
  -> normalize creator-provided content
  -> split into one item per platform/community
  -> generate a target-specific draft
  -> validate facts, links, media, target, and length
  -> manual review and explicit approval
  -> official platform API
```

The public template stops at review. Publisher nodes are disabled, the unauthenticated intake webhook is disabled, and `publish_allowed` remains `false`. Reddit OAuth submission will only be enabled after Reddit grants API access.

## Supported draft targets

X, Bluesky, Reddit, Bilibili dynamic/video, YouTube Community/video, Xiaohongshu, Xiaoheihe, Ko-fi, Afdian, indienova, itch.io, and Discord.

Each subreddit, itch.io project, and Discord channel becomes an independent draft target. A failed target does not discard successful drafts for other targets.

## Import

1. Run n8n 2.38 or newer.
2. Import [`workflow/sayori-content-publisher.json`](workflow/sayori-content-publisher.json).
3. Add your own OpenAI-compatible model credential to `Gemini platform drafts`, or replace that node with your preferred model.
4. Keep all publisher nodes disabled until their official credentials and an explicit approval step are configured.
5. Keep the form protected with n8n user authentication.
6. Run `node test-template.mjs` before deployment.

Platform prompts are documented in [`docs/platform-prompts.md`](docs/platform-prompts.md). Reddit application details are in [`docs/reddit-data-api-application.md`](docs/reddit-data-api-application.md).

## Security and data handling

- No API keys, OAuth secrets, webhook URLs, credentials, execution logs, or server addresses are included.
- Secrets belong in n8n Credentials or the deployment secret store, never in form input or workflow exports.
- The workflow processes content supplied by its operator. It does not fetch Reddit feeds or retain Reddit user data.
- Source content is sent to the model provider configured by the operator.
- Production deployments should keep n8n access-controlled and use a persistent idempotency store before enabling publication.

## License

MITNC-1.0 (MIT + No Claude)
