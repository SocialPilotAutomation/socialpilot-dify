# Privacy Policy

This plugin connects Dify to SocialPilot. It is a thin connector: it does not collect, store or log user data of its own.

## Data sent to a third party

During sign-in, Dify sends you to SocialPilot's login page (`secure.socialpilot.co`); the plugin then exchanges the returned code for tokens there. Your SocialPilot password is entered only on SocialPilot's page and is never seen by the plugin.

When a tool runs, the plugin sends the following to SocialPilot's MCP server (`mcp.socialpilot.co`), a third-party service:

- **Your SocialPilot credential**, so SocialPilot can authenticate the request: either the OAuth access token (in the `Authorization` header) or your API key (in the request URL, the format SocialPilot's server requires).
- **The tool's inputs**: post text, account and group IDs, schedule time, media URLs, filters such as platform or status, and any extra JSON arguments you provide.

SocialPilot's handling of this data is covered by SocialPilot's own privacy policy: https://www.socialpilot.co/privacy-policy

## Data stored

- The plugin stores nothing itself. Your API key or your access and refresh tokens, and the admin's OAuth client secret, are kept by Dify in its encrypted credential storage.
- The plugin does not write post content, account data, API keys or tokens to logs. Error messages have them removed.

## Data returned

Results from SocialPilot (account lists, post details, statuses) are returned to your Dify app only, and are kept or discarded according to how your Dify app is configured.

## Contact

For privacy questions about this plugin, email sankalp.uprit@group.one or open an issue at https://github.com/SocialPilotAutomation/socialpilot-dify/issues.
