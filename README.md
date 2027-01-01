# CalcBotYT

CalcBotYT is a Python bot that monitors top-level comments from a YouTube video. When a comment contains `@CalcBotYT` followed by a math expression, the bot calculates the result and replies. It checks for comments every 60 seconds and can update its reply if a processed comment is edited.

## Calculator

Supported operations:

- Addition, subtraction, multiplication, division, and exponentiation (`+`, `-`, `*`, `/`, `^`)
- A single trailing `=` is accepted
- Square roots with `sqrt(...)` or `√`; use parentheses around a multi-part radicand, such as `√(2+2)`
- Implicit multiplication, such as `2pi` and `3(4+1)`
- Percentages on numeric literals, such as `15%`
- Factorials, such as `5!`
- Scientific notation, such as `2.5e-4`

Constants: `pi`, `e`

Functions: `sqrt`, `abs`, `floor`, `ceil`, `log` (base 10), `ln` (natural log), `sin`, `cos`, `tan`, `asin`, `acos`, and `atan`. Trigonometric functions use radians.

The evaluator accepts expressions up to 200 characters and 50 AST nodes. Exponents are limited to an absolute value of 100, factorials to 69, and results to an absolute value of `1e100`.

Example comment:

```text
@CalcBotYT sqrt(3^2 + 4^2)
```

## Setup

### Requirements

- Python 3
- A Google account with access to the YouTube channel that should post replies
- A Google Cloud project with the YouTube Data API v3 enabled

Install dependencies from the project directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Configure YouTube authorization

1. In Google Cloud Console, enable **YouTube Data API v3**.
2. Configure the OAuth consent screen. For personal use, keep the app in **Testing** and add your Google account as a test user.
3. Create an OAuth client ID with application type **Desktop app**.
4. Download the client JSON and save it in the project directory as `credentials.json`.

The first run opens a browser for authorization. Sign in with the Google account that manages the channel you want to reply from, select the appropriate YouTube channel if prompted, and verify the channel identity printed in the terminal.

OAuth refresh tokens for apps in Testing generally expire after seven days, so the bot will need to be authorized again. Publishing this source repository does not publish or verify your OAuth app. Allowing other people to authorize their accounts may require production branding and Google verification.

### Configure the video

Create a file named `video_url.txt` in the project directory. Put exactly one YouTube video URL on a single line:

```text
https://www.youtube.com/watch?v=YOUR_VIDEO_ID
```

This file is intentionally not included in the repository. Create it locally after cloning or downloading the project.

### Run the bot

From the project directory:

```powershell
python main.py
```

The bot loads existing comments at startup and does not process historical, untracked comments. To test it, start the bot first and then post a new comment containing a calculation.

Stop it with `Ctrl+C`.

## Local files and privacy

The bot uses OAuth scope `youtube.force-ssl` to read comments and post replies as the authorized channel. It stores processed comment text and comment/reply IDs in `comments.db`; OAuth tokens are stored in `token.json`.

Keep these local files private:

- `credentials.json`
- `token.json`
- `comments.db`
- `video_url.txt`

The bot uses the YouTube Data API and is subject to its quota and YouTube policies; polling videos with many comments can consume quota more quickly.
If the API reports `quotaExceeded`, the bot stops instead of retrying an exhausted quota. Check the quota usage for the Google Cloud project in Google Cloud Console; restarting the bot does not restore quota.

## Tests

Run the test suite with:

```powershell
python -m unittest -v
```

This will run both `test_calculator.py` and `test_main.py`.

## License

This code is under an MIT license. Feel free to use, modify and distribute it however you like!
