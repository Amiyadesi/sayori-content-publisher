# Sayori Content Publisher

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
