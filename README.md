# ServerCV | Professional Discord Resumes

Build a verified portfolio of your server contributions. Perfect for staff applications and sharing your achievements in the Discord community.

Check out the website at https://servercv.com.

## Motivation

I’ve been using AI for a while, but mostly in the classic "copy–paste from chatbot into VS Code" workflow. It worked, but it always felt like I was babysitting the model more than actually coding with it. With the release of Gemini 3 and all the hype around agentic workflows, I finally decided to try using agents directly inside my editor instead of bouncing between websites.

But I already knew from experience that asking an LLM to generate a complex project from scratch is extremely hit-or-miss. Most of the time, it gives you something impressive-looking but completely not what you actually wanted. So this project, I started by writing a very simple skeleton code myself from scratch, just enough structure so the agents had something grounded to build on.

From there, most of the code was created through agents using Gemini Pro 3 (and occasionally Grok Code Fast 1). Instead of writing myself, I guided the agents through iterative prompting, architecture adjustments, and plenty of debugging AI-generated code. It took around 50 prompts and 8 full hours to get from the skeleton code to the full initial commit (it definitely would have taken more than 8 days without AI).

Agentic development is exciting, but still far from magic. The agents handled boilerplate and repetitive tasks really well, but debugging was chaotic. Sometimes they nailed entire features in one go; other times they confidently broke things that previously worked. I still had to understand the code deeply and manually steer the agents when they drifted off course. But despite the rough edges, building ServerCV this way was genuinely fun. Watching an agent reason, plan, and attempt to build features that just previously existed in my brain felt surreal.

## Rebuild

A year later, in November 2026, I had the whole thing rebuilt for fun, by an AI agent again, this time running on Fable 5.2 and GPT-6.2 Astra. I did not write a skeleton, a line of code, or a design document, and I gave zero thought to the system design.

The entire rebuild came out of one chat: 25 short messages from me in under two hours. Almost all of them were opinions on how it should look and feel, plus a few ground rules. The agent did the rest on its own. It planned, designed, built, tested and deployed the app, and fixed its own bugs along the way.

A year ago I wrote that agentic development was "exciting, but still far from magic", and that I had to understand the code deeply and steer the agents by hand. This time my only job was having opinions. I never opened the code. Going from 50 prompts and 8 hours of babysitting to this, in one year, is hard for me to believe.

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

## Deployment

Every push to `main` is deployed by the `deploy` job in `.github/workflows`. It connects to the server over SSH, pulls `main` and runs `scripts/deploy.sh`, which rebuilds and restarts the containers, checks they stay up and goes back to the last good commit if they do not.

The job needs three repository secrets: `VPS_SSH_KEY` (private key that is only allowed to deploy), `VPS_HOST` (`user@host`) and `VPS_KNOWN_HOSTS` (the server's host key line). To deploy by hand, run `scripts/deploy.sh` on the server.

## License

This project is licensed under the [MIT License](LICENSE).
