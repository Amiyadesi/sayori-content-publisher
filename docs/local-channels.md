# 可选发布通道

只想把剪映成片、封面、文案整理成发布包时，可以跳过所有账号设置。配置下面的凭证后，先看工作台的最终预览，逐个平台确认账号、可见范围、正文和附件。配置成功仅表示找到了凭证，凭证是否有效要由平台校验

## 先接一条通道

| 平台 | 发出的内容 | 需要准备 |
| --- | --- | --- |
| YouTube 视频 | 本地 MP4、标题、简介、可见性与选定声明 | 在本机运行一次下方授权助手 |
| Bluesky | 正文和其中的普通网页链接 | `SAYORI_BLUESKY_HANDLE` 与 `SAYORI_BLUESKY_APP_PASSWORD` |
| Discord | 正文，禁用提及通知 | `SAYORI_DISCORD_WEBHOOK`，可选 `SAYORI_DISCORD_GUILD_ID` |
| X | 正文，可能产生 API 费用 | `SAYORI_X_USER_TOKEN`，需要用户写权限 |

文字通道不会附带本地视频、图片或单独的标题。要分享视频，先确认视频链接对读者可见，再把它放进待审正文。未列出的平台继续使用发布包，进入官方编辑器确认封面、标签、授权和 AI 披露

### 真实发送需要单独开启

默认关闭。准备好账号后，只给需要的平台设置一个能识别账号或目标频道的标签。标签来自你的输入，没有调用额外的账号资料权限。请自行核对标签确实对应当前凭证。下面的表格列出了可用名称

| 目标 | 标签环境变量 |
| --- | --- |
| YouTube | `SAYORI_YOUTUBE_VIDEO_LABEL` |
| Bluesky | `SAYORI_BLUESKY_LABEL` |
| Discord | `SAYORI_DISCORD_LABEL` |
| X | `SAYORI_X_LABEL` |

在准备发布的那次启动前，再在同一终端设置 `SAYORI_LIVE=1` 和对应账号标签。下面用 Windows PowerShell 举例。使用完毕关闭该终端，不要把这个开关设成全系统永久启用

```powershell
$env:SAYORI_YOUTUBE_VIDEO_LABEL = Read-Host "请填实际授权的频道名"
$env:SAYORI_LIVE = '1'
```

单独开启后仍需进入工作台预览并逐条确认。修改正文、账号或视频文件后重新审核。确认码约 15 分钟有效。发前最后检查有无遗漏的链接、音乐署名、AI 声明和儿童受众声明

### YouTube 首次授权

1. 在 [Google Cloud 控制台](https://console.cloud.google.com/apis/library/youtube.googleapis.com) 选择自己的项目并启用 YouTube Data API v3。在 Google Auth Platform 配置应用信息和受众。若应用在外部测试模式，把自己的账号加入测试用户
2. 在 [Clients](https://console.cloud.google.com/auth/clients) 新建 **桌面应用** OAuth 客户端，下载 JSON。将它留在自己的私密目录，不放进仓库、聊天、素材包或公共网盘
3. 在本项目目录打开终端，Windows 输入 `py -3 youtube_setup.py`，macOS 或 Linux 输入 `python3 youtube_setup.py`。按提示粘贴 JSON 绝对路径。也可直接将路径作为首个参数，例如 `py -3 youtube_setup.py "C:\Users\Me\Downloads\client.json"`
4. 在系统浏览器核对 Google 账号和 **目标 YouTube 频道**，确认仅授予上传权限。程序通过 PKCE、随机 state 和仅绑定 127.0.0.1 的临时端口完成回调，等待时间约 5 分钟。浏览器显示收到授权码后，回到终端查看是否完成
5. 确认最终使用的账号标签和上述开关后，重启工作台。首次真实试传建议使用一段你有权上传的短 MP4，明确选中 **private** 后再确认。最后到 [YouTube Studio](https://studio.youtube.com/) 核验频道、可见性、受众声明和转码进度。即使选 private，文件仍会上传给 YouTube

授权助手只申请 `https://www.googleapis.com/auth/youtube.upload`，不会上传视频，也不申请读取频道分析数据的权限。授权成功后，客户端 ID、客户端密钥和刷新令牌会以明文保存在本机 `data/youtube.env`。只在自己的账号可访问的目录使用，勿分享整个运行目录。可在 [Google 账号](https://myaccount.google.com/connections) 撤销授权，再删除本机文件。更换频道或刷新授权时用 `py -3 youtube_setup.py --replace`，新授权成功后才会替换现有配置

已有 OAuth 配置也可直接使用下列进程环境变量。只选一个来源。程序依次查看进程环境、local.env、data/youtube.env，发现 YouTube 授权字段即使用该来源，不会跨文件拼接凭证。令牌过期后先移除对应变量，再使用刷新令牌

- `SAYORI_YOUTUBE_ACCESS_TOKEN`
- 或同时设置 `SAYORI_YOUTUBE_CLIENT_ID`、`SAYORI_YOUTUBE_CLIENT_SECRET`、`SAYORI_YOUTUBE_REFRESH_TOKEN`

上传前请确认 `private`（私享）、`unlisted`（持链接可看）或 `public`（公开）。请按可见性可能立即生效来审核，实际结果以平台回执和频道页面为准。工作台设置为不主动通知订阅者。上传成功仅表示收到视频 ID，不保证转码和审核已完成

可参考 [桌面 OAuth 流程](https://developers.google.com/identity/protocols/oauth2/native-app)、[视频上传接口](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert) 与 [分块上传协议](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol)。本地适配器通过 resumable 会话分块传输，仅处理正常的进度确认，不会在中断后后台续传，也不保存签名会话地址

### Bluesky、Discord 与 X

在本机设置进程环境变量后再从同一终端启动工作台。不要把令牌写进投稿内容或公开配置。下例用 PowerShell 隐藏输入，不在历史记录里写出密钥

```powershell
$env:SAYORI_BLUESKY_HANDLE = Read-Host "Bluesky handle"
$env:SAYORI_BLUESKY_APP_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host "Bluesky app password" -AsSecureString)).Password
```

- **Bluesky** 支持托管在 bsky.social 的账号。使用 [App Password](https://bsky.app/settings/app-passwords)，勿填账号主密码。正文中的 HTTP(S) 链接按 UTF-8 字节范围生成可点击的链接。含复杂标点的 URL 建议单独放一行。仅发送普通根帖，不自动提及用户、生成卡片或转贴。参考 [认证](https://atproto.com/guides/sdk-auth) 与 [创建帖子](https://atproto.com/blog/create-post)
- **Discord** 在你有管理权限的目标频道创建专用 [Incoming Webhook](https://docs.discord.com/developers/resources/webhook)，把完整的 `https://discord.com/api/webhooks/…` 地址填入环境变量。一个地址对应一个通道，不能在稿件中覆盖。只处理普通文字频道，不支持需指定帖名的论坛频道。Webhook 地址具有发信能力。发送时使用 `wait=true` 获取消息 ID，`allowed_mentions.parse=[]` 禁用提及通知。若响应中没有服务器 ID，配置 `SAYORI_DISCORD_GUILD_ID` 才能拼出消息链接
- **X** 需本人账号的 [OAuth 2.0 用户令牌](https://docs.x.com/fundamentals/authentication/guides/v2-authentication-mapping)，授权范围为 `tweet.read tweet.write users.read`。仅调用 [POST /2/tweets](https://docs.x.com/x-api/posts/create-post)，不自动续签、回复或发线程。发送前在开发者后台确认 [按量计费和额度](https://docs.x.com/x-api/getting-started/pricing)，含链接的帖子可能更贵。没有合适权限或不想支付 API 费用时，改用手动发布包

### 字数与中断处理

本地预检采用保守上限。YouTube 标题 100 字，简介 5000 字，两者不能含尖括号。Bluesky 以 300 个 Unicode 码点预检，Discord 以 2000 个 UTF-16 单元预检。X 参考 [官方计数规则](https://docs.x.com/fundamentals/counting-characters) 对常见字符与链接估算 280 个加权字符。组合表情、国际化域名等可能与平台有差异，请人工核对。程序不会为通过校验擅自截短文案

一旦超时、回执不完整或上传中断，请先直接到对应账号核实。发布请求可能已经成功，程序不会自动重发。若平台已经出现相应内容，请记录现有链接，不要再次点击发布。仅改文案、重新选片、更换凭证或切换目标时都应重新核对审核内容

### 验证范围

运行 `python -m unittest discover -s tests -p test_channels.py -v`。测试使用假凭证和模拟 HTTPS 响应，OAuth 测试仅访问 127.0.0.1。未使用真实授权账号或向平台发布测试内容
