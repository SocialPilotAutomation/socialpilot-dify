# SocialPilot

Create, schedule, draft and monitor social media posts in [SocialPilot](https://www.socialpilot.co) from Dify workflows, chatflows and agents.

SocialPilot manages posting to Facebook, Instagram, LinkedIn, X (Twitter), TikTok, Pinterest, YouTube, Threads, Google Business Profile and more. This plugin lets a Dify app write a post and hand it to SocialPilot for publishing, or check what is queued, published or failing.

**Source code:** https://github.com/SocialPilotAutomation/socialpilot-dify
**Publisher:** SocialPilot. **Contact:** sankalp.uprit@group.one

## Tools

| Tool | SocialPilot action | What it does |
| --- | --- | --- |
| User Info | UserInfo | The signed-in user's id, email and username. |
| List Accounts | AccountList | Connected accounts with their **loginIds**. Filter by name, platform, group, client or team member. |
| List Groups | GroupList | Account groups with their groupIds. |
| Create Post | CreatePost | Text, image, article or LinkedIn PDF post on one or more accounts: add to queue, share now, share next, or schedule. Optional first comment. |
| Create Draft | CreateDraft | Saves a text, image or article draft. Nothing is published. |
| List Posts | QueuedPosts / DeliveredPosts / ErrorPosts / UnscheduledPosts | Posts by status, with search, account, platform and date filters. |
| List Drafts | DraftList | Drafts, with filters. |
| Get Post or Draft | ViewPost / ViewDraft | Full details of one post or draft. |
| Empty Schedule Days | EmptyScheduleDays | Dates in a range with nothing scheduled. |
| Holiday Calendar | HolidayList | Holidays in a date range (US, UK, DE, CA, NL, AU, IN, other). |
| Page Analytics | PageAnalytics | Account analytics: overview totals, per-post list, or detail cards by topic. |
| Post Performance | ViewPostPerformance | Likes, reach, impressions and more for one published post. |
| Brand Voice | getBrandContext | Tone, style and vocabulary learned from past posts. |
| List Actions / Run Action (advanced) | any | See and call any server action directly with JSON arguments. |

Platforms can be given by name or ID: twitter (1), linkedin_profile (3), facebook (5), linkedin_page (9), pinterest (14), instagram_personal (15), gbp (21), tiktok (24), instagram (25), youtube (26), threads (27), bluesky (52).

Schedule times use SocialPilot's format `YYYY-MM-DD HH:mm`, e.g. `2026-12-24 10:00`. Dates use `YYYY-MM-DD`. Inputs are checked before anything is sent, so a typo never creates a half-made post.

## Setup

Install the plugin from Dify Marketplace (Plugins > Marketplace > search "SocialPilot"), then choose how to sign in. Both work with every tool.

### Option A: API key (quickest, for your own account)

1. In SocialPilot, click your profile icon (top right) > **Security** > **API Key**, and copy the key.
2. In Dify, open Tools > SocialPilot > **Add API key**, paste it and save. Dify checks the key with SocialPilot before saving.

### Option B: OAuth (for teams, or when other people connect their own SocialPilot accounts)

1. **Admin, once:** open Tools > SocialPilot > **OAuth client settings** and copy the **Redirect URI** Dify shows. Register a client for it with SocialPilot (it supports dynamic client registration; the source repo includes `register_client.py`). Paste the client ID and client secret into Dify and save. Leave **Scopes** as `openid email`.
2. **Each user:** click **Authorize**, sign in on SocialPilot's page and allow access. Dify stores the tokens (encrypted) and refreshes them automatically.

### Required credentials

- **Option A:** a SocialPilot API key.
- **Option B:** an OAuth client ID and secret (set once by the admin). The client must be confidential (have a secret) and allow the `authorization_code` and `refresh_token` grants.
- Either way, the plugin can see and do only what that SocialPilot user can.

## Usage

### Example: AI-written post in a workflow

1. Add an **LLM** node that writes the post text.
2. Add **SocialPilot > List Accounts** (or hard-code your account IDs).
3. Add **SocialPilot > Create Post**: *Post type* = Text, *Text / caption* = the LLM output, *Account login IDs* = e.g. `12345,67890`, *When to publish* = Schedule, *Schedule time* = `2026-12-24 10:00`.

### Example: agent

Add the SocialPilot tools to an Agent app and ask, for example:

- "List my LinkedIn accounts."
- "Schedule 'Happy holidays from the team!' to all accounts in the Marketing group for 24 Dec at 10am IST."
- "Which posts failed this week?"
- "Which days next week have nothing scheduled? Draft posts for the upcoming holidays in India."

The agent calls List Accounts / List Groups to find IDs, then Create Post.

## Connection

The plugin contacts two SocialPilot hosts over HTTPS and nothing else:

- `secure.socialpilot.co` (OAuth only): the authorize and token endpoints (`/oauth2/authorize`, `/oauth2/token`).
- `mcp.socialpilot.co`: SocialPilot's official MCP server (Streamable HTTP, JSON-RPC). With OAuth, requests go to `https://mcp.socialpilot.co/mcp` with `Authorization: Bearer <access token>`. With an API key, they go to `https://mcp.socialpilot.co/<API key>/mcp`, the format SocialPilot's server expects.

Endpoints follow SocialPilot's published metadata at `https://mcp.socialpilot.co/.well-known/oauth-authorization-server`. API keys and tokens never appear in logs or error messages.

For a server action without a dedicated tool, use **List Actions** to see its input schema and **Run Action** to call it.

## Privacy

See [PRIVACY.md](PRIVACY.md).

## Support

Open an issue at https://github.com/SocialPilotAutomation/socialpilot-dify/issues or email sankalp.uprit@group.one. For questions about your SocialPilot account, plan or API access, contact SocialPilot support.
