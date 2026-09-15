# Reddit Data API application

## Project

- Name: Sayori Content Publisher
- Operator: `u/Amiya_desi`
- Type: personal, self-hosted creator workflow
- Expected volume: a few manually approved posts per week
- Intended communities: `r/godot`, `r/IndieDev`, and `r/gamedev`, when relevant and permitted

## Purpose

The app helps its operator consistently share original game-development updates, technical learnings, and creator content with relevant Reddit communities. All source content is created by the operator. Every Reddit draft is adapted for one manually selected subreddit, reviewed against that community's rules, and explicitly approved before submission.

## Reddit actions

After API approval, the integration will use OAuth on the operator's own Reddit account with minimal `identity`, `read`, and `submit` access.

For each submission, the operator will:

1. prepare and review a Reddit-specific draft;
2. manually choose the target subreddit;
3. check the current subreddit rules;
4. explicitly approve that submission;
5. allow the workflow to submit only that approved post.

## Why not Devvit

The workflow starts in an external, self-hosted n8n instance and coordinates several publishing destinations. It is not installed in a subreddit and does not begin from a Reddit-hosted UI. Devvit user actions therefore do not fit the external approval and publishing flow.

## Explicit exclusions

The app does not automate subreddit discovery, cross-posting, comments, votes, messages, or engagement. It does not scrape or bulk-collect Reddit content, resell or redistribute Reddit data, train AI/ML models on Reddit data, or provide access to other users.

The public workflow template intentionally keeps all publisher nodes disabled pending platform approval and operator credential configuration.
