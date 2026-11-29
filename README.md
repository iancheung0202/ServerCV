# ServerCV | Professional Discord Resumes

Build a verified portfolio of your server contributions. Perfect for staff applications and sharing your achievements in the Discord community.

Check out the website at https://servercv.com.

## Motivation

I’ve been using AI for a while, but mostly in the classic "copy–paste from chatbot into VS Code" workflow. It worked, but it always felt like I was babysitting the model more than actually coding with it. With the release of Gemini 3 and all the hype around agentic workflows, I finally decided to try using agents directly inside my editor instead of bouncing between websites.

But I already knew from experience that asking an LLM to generate a complex project from scratch is extremely hit-or-miss. Most of the time, it gives you something impressive-looking but completely not what you actually wanted. So this project, I started by writing a very simple skeleton code myself from scratch, just enough structure so the agents had something grounded to build on.

From there, most of the code was created through agents using Gemini Pro 3 (and occasionally Grok Code Fast 1). Instead of writing myself, I guided the agents through iterative prompting, architecture adjustments, and plenty of debugging AI-generated code. It took around 50 prompts and 8 full hours to get from the skeleton code to the full initial commit (it definitely would have taken more than 8 days without AI).

Agentic development is exciting, but still far from magic. The agents handled boilerplate and repetitive tasks really well, but debugging was chaotic. Sometimes they nailed entire features in one go; other times they confidently broke things that previously worked. I still had to understand the code deeply and manually steer the agents when they drifted off course. But despite the rough edges, building ServerCV this way was genuinely fun. Watching an agent reason, plan, and attempt to build features that just previously existed in my brain felt surreal.

## The 2026 Rebuild

A year later, in November 2026, I rebuilt the whole thing for fun, using AI agents again. Nobody asked for it. I wanted to see how far the tools had come since that first 8-hour run.

The original was one 2,483-line Python file that wrote its HTML as strings, with a look that gave away how it was made. This version keeps the same idea, data and links, but everything else was written again:

- The site borrows Discord's own layouts: a profile card with a tenure timeline, a member list for each server, an audit log for every role, and a dashboard shaped like the Discord client.
- Server owners and admins can approve or reject a request straight from the bot's message in Discord, and `/cv` shows someone's record without leaving the app.
- The code is a handful of small flat modules with real templates, one stylesheet and a test suite.
- Security was redone: login state checks, CSRF, strict input and payment checks, and Discord tokens are no longer stored.

## How It Works

1. **Connect**: Log in with Discord and pick a server you own, administer or moderate.
2. **Verify**: The server's owner or an admin confirms your role, on the site or from the bot's message in Discord.
3. **Showcase**: Share one profile link in staff applications.

## Tech Stack

- **Backend**: Python, Flask, gunicorn
- **Database**: Firebase Realtime Database
- **Authentication**: Discord OAuth2
- **Bot**: discord.py
- **Frontend**: Jinja templates, one hand-written stylesheet, a little plain JavaScript
- **Payments**: PayPal Integration

## Development

Copy `.env.example` to `.env`, fill it in, and run `docker compose up -d`. Tests run with `pytest`.

## License

This project is licensed under the [MIT License](LICENSE).
