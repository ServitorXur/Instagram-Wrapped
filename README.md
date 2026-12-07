# Instagram Wrapped

A Wrapped-style year recap for **your own** Instagram account. A small Python script downloads your posts and their stats through Meta's official API. A web page then turns them into swipeable cards you can save as images and post as a story or a feed carousel.

---

## What you get

A set of cards, written in your account's voice ("We posted…", "Our top post") so you can share them with your followers:

1. **Intro**: your username, profile picture (optional) and the year
2. **How much you posted**: photos and videos (each carousel slide counts), posts, how often, total views and accounts reached
3. **People showed up**: total views, likes, comments, saves and shares, and how often someone liked a post
4. **Top post**: its picture, caption and stats
5. **Most liked posts**: top 5, with pictures
6. **Most viewed posts**: top 5
7. **Most commented on posts**: top 5
8. **Top Reel**: by views
9. **Most saved and most shared post**
10. **Biggest month**: a month-by-month chart, plus your best weekday and hour
11. **Top formats**: Carousels, Reels, Photos, Videos
12. **Top commenters** (optional, off by default): the 5 people who commented most
13. **Share card**: everything on one screen

Images come in two sizes: **story** (1080×1920) and Instagram **portrait** (1080×1350, 4:5) for feed posts. There's also a separate **"Accounts you should follow"** card for shouting out other accounts.

## Quick start

If you already have a token (steps 2 to 8 explain how to get one):

```
pip install -r requirements.txt
python src/ig_wrapped_fetch.py --year 2026 --tz America/New_York
python src/render_cards.py --size portrait --avatar my_profile_picture.jpg
```

Your cards are then in `ig_output/cards/`.

---

## 1. What this is, and what it can't do

- It works **only for accounts you own**, through your own login token. It can't read anyone else's stats.
- Saves, shares, views and reach are numbers only the account owner can see. That's why you need your own token.
- **Instagram doesn't say who liked a post**, only how many likes it got. So there's a Top commenters card but no "top likers" card.
- **Stories aren't included.** The API only shows them for 24 hours.
- Some older posts don't have every metric. Those stay blank and count as 0.
- "Reach" is the reach of each post **added up**. Someone who saw 10 of your posts is counted 10 times.
- Everything runs on your computer. Nothing is uploaded anywhere.

## 2. What you need

- An **Instagram Professional account** (Creator or Business). Switching from a personal account is free: Instagram app → Settings → **Account type and tools**.
- A **Facebook Page** you're an admin of. Any Page works, even an empty one.
- **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during install.
- **Chrome or Edge**, to save the cards as images.
- This project, downloaded: the green **Code** button on GitHub → **Download ZIP**, then unzip it.

## 3. Link your Instagram account to your Facebook Page

This has to be done in the **Instagram mobile app**. The option isn't on instagram.com.

1. Instagram app → your profile → **Edit profile**.
2. Under **Public business information**, tap **Page**.
3. Pick your Facebook Page (or create one) and confirm.

Or from Facebook: your Page → **Settings** → **Linked accounts** → **Instagram** → Connect.

> Linking the two in **Accounts Center** alone is not enough. That's a different kind of link, and the API won't see your Instagram account.

## 4. Create a Meta developer app

1. Go to [developers.facebook.com](https://developers.facebook.com) and log in with the Facebook profile that is admin of the Page. If it's your first time, accept the developer terms.
2. **My Apps** → **Create App**. If asked for a type, choose **Business**. If asked for a use case, choose **Other**, then Business.
3. Give it any name. Leave it in **Development mode**. You don't need App Review, because you only read your own account.

## 5. Add the permissions

In your app: **Use cases** → **Customize** → **Permissions and features**. Add these five:

| Permission | Why |
|---|---|
| `instagram_basic` | List your posts, and look up accounts for the follow card |
| `instagram_manage_insights` | Saves, shares, reach, views |
| `instagram_manage_comments` | Comments (for the Top commenters card) |
| `pages_show_list` | Find your Page |
| `pages_read_engagement` | Find the Instagram account linked to the Page |

Meta renames these menus often ("Facebook Login", "Unified login", …). If you can't find them, skip ahead: you can also tick the permissions in step 6.

## 6. Get your access token

1. Open **Tools** → **[Graph API Explorer](https://developers.facebook.com/tools/explorer/)**.
2. On the right, under **Meta App**, pick your app.
3. Under **User or Page**, choose **Get User Access Token**.
4. Tick the five permissions from step 5, then click **Generate Access Token**.
5. A Facebook popup opens. **Select your Page and your Instagram account** when it asks which ones the app can use. If you skip this, the script finds nothing.

The long string that now appears in the **Access Token** box (it starts with `EAA`) is your token. **Treat it like a password.** Don't paste it into chats, issues, screenshots or code.

This token lasts **about 1 hour**, which is plenty for one run. For one that lasts about 60 days, see [Optional: a 60-day token](#optional-a-60-day-token).

## 7. Check that it worked

Still in Graph API Explorer, replace the query box with:

```
me/accounts?fields=name,instagram_business_account{id,username,media_count}
```

and click **Submit**. You should see your Page name and, inside `instagram_business_account`, your Instagram username.

> **Don't share this output.** Without the `fields=` part, it also contains access tokens for your Pages.

## 8. Give the token to the script

Pick one of these. The token **never goes into a code file**.

**Option A: a `.env` file (easiest, remembered between runs).** In the project folder, copy `.env.example` to a new file named `.env` and put your token after `IG_TOKEN=`:

```
IG_TOKEN=EAA...your token...
```

`.env` is in `.gitignore`, so git won't pick it up.

**Option B: an environment variable for this terminal window only.**

- Mac/Linux: `export IG_TOKEN="EAA...your token..."`
- Windows PowerShell: `$env:IG_TOKEN="EAA...your token..."`

## 9. Download your year

Open a terminal in the project folder (Windows: in the folder, right-click → **Open in Terminal**), then:

```
pip install -r requirements.txt
python src/ig_wrapped_fetch.py --year 2026 --tz America/New_York
```

Use your own timezone after `--tz` ([list of names](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones)), so "best month, weekday and hour" match your clock. Without it, UTC is used.

It prints a line per post. A few hundred posts take a few minutes. When it's done, the `ig_output` folder holds:

- `summary.json`: the numbers the cards use, plus the pictures of your top posts (saved inside the file, because Instagram's picture links expire)
- `posts.csv`: every post with its stats (opens in Excel or Google Sheets)
- `comments.csv`: every comment and reply

| Option | What it does |
|---|---|
| `--year 2025` | Which year (default: this year) |
| `--tz Europe/London` | Your timezone (default `UTC`) |
| `--no-comments` | Skip comments. Faster, and no Top commenters card |
| `--out some_folder` | Where to write the files (default `ig_output`) |

## 10. Make the cards

### Save all the cards as images

```
python src/render_cards.py --size portrait --avatar my_profile_picture.jpg
```

This saves every card as a PNG in `ig_output/cards/`. Your Chrome or Edge draws them without opening a window, so there's nothing else to install. Post them as a story, or as a carousel post (up to 20 images).

| Option | What it does |
|---|---|
| `--size story` | 1080×1920, for stories (the default) |
| `--size portrait` | 1080×1350, Instagram's 4:5 portrait size for feed posts |
| `--avatar me.jpg` | Your profile picture (PNG, JPG, WebP or GIF) on the intro and share cards |
| `--commenters` | Add the Top commenters card, with usernames hidden (`f*****1`) |
| `--commenters --show-names` | Show the real usernames. Ask those people before you post it |
| `--out some_folder` | Save the PNGs somewhere else |
| `--browser PATH` | Use this browser if Chrome or Edge isn't found on its own |

### Or look through them in your browser

1. Open `wrapped/index.html` in your browser (double-click it).
2. Optional: click **Add a profile picture**. It stays on your computer.
3. Optional: tick **Include a Top commenters card**. Keep **Hide commenter usernames** ticked if you'll post it publicly.
4. Click **Open summary.json** and pick `ig_output/summary.json`.
5. Tap the right side of a card (or press →) to go forward, the left side to go back.
6. **Download PNG** saves the current card at story size. This works in Chrome, Edge and Firefox. In Safari, take a screenshot instead.

### An "Accounts you should follow" card

```
python src/follow_card.py natgeo nasa --avatar my_profile_picture.jpg --size portrait
```

List the usernames you want to shout out (without the @). For each one, the script asks Instagram, through the same official API and token, for its profile picture, name and follower count. It only keeps accounts with **more than 1,000 followers**, and it says why it skipped any others. Only Business or Creator accounts can be looked up this way.

| Option | What it does |
|---|---|
| `--size story` / `portrait` / `square` | 1080×1920 (default), 1080×1350 or 1080×1080 |
| `--min-followers 5000` | Change the follower cutoff |
| `--avatar me.jpg` | Your profile picture at the top |
| `--no-fetch` | Draw again from the last lookup without asking Instagram, e.g. to try another size |

The PNG is saved as `ig_output/cards/accounts-to-follow-<size>.png`.

### Optional: a 60-day token

1. In your Meta app: **App settings** → **Basic**. Copy the **App ID** and **App secret** into `.env` as `META_APP_ID=` and `META_APP_SECRET=`.
2. With a fresh token from step 6 in `IG_TOKEN`, run:

```
python src/ig_wrapped_fetch.py --exchange-token
```

It swaps the token for one that lasts about 60 days and saves it in `.env`. It doesn't print the token, on purpose.

## 11. Security and privacy

- **Your token is a password** to your account's data. It's only read from `.env` or an environment variable, sent in a request header, and blanked out of every error message.
- **If your token ever ends up somewhere public** (a commit, an issue, a screenshot, a chat), revoke it right away:
  - Instagram app → Settings → **Apps and websites** → remove the app, **or**
  - your Meta app → **App settings** → **Basic** → **Reset** the app secret, and generate a new token.
  Short-lived tokens expire on their own within the hour. 60-day tokens don't, so revoke those.
- **Never commit your real data.** `ig_output/`, `.env`, all `.csv`/`.json` files and pictures in the main folder are in `.gitignore`. Your output contains other people's usernames and comments, which is their personal data.
- If you fork this: CI checks every push for token-like strings and data files. For a local check before each commit: `pip install pre-commit && pre-commit install`.

## 12. What can go wrong

| Problem | Fix |
|---|---|
| **"No Instagram account found on your Pages"** / the Instagram block is missing in step 7 | The account isn't linked to the Page the right way (step 3, mobile app, not Accounts Center). Or you didn't select the Page and Instagram account in the token popup (step 6.5). Or the account is still Personal (step 2). |
| **The Page doesn't appear at all** | The Facebook profile you used isn't an admin of the Page, or `pages_show_list` isn't ticked. |
| **Error code 190** | The token expired (they last about 1 hour) or was revoked. Get a new one (step 6). |
| **Error code 10 or 200** | A permission is missing. Get a new token with all five permissions from step 5 ticked. |
| **Saves/shares/views are blank** | `instagram_manage_insights` is missing, or the posts are older than the account's switch to Professional. Meta doesn't keep insights for those. |
| **"Rate limited, waiting…"** | Meta limits how many calls you can make per hour. The script waits and retries. If it gives up, wait an hour and run again. |
| **"Unknown timezone"** | Use a name from the [tz list](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones), like `America/New_York`. |
| **Follow card: "not found"** | Check the spelling. Personal accounts can't be looked up, only Business and Creator accounts. |
| **"Couldn't find Chrome or Edge"** | Install one, or pass `--browser` with the path to it. |
| **Download PNG doesn't work** | Use Chrome, Edge or Firefox, or save every card at once with `python src/render_cards.py`. |

## 13. Terms

This uses Meta's official Graph API, with your own token, on your own account. No scraping, no passwords, no browser automation of Instagram. It isn't affiliated with, endorsed by, or connected to Meta, Instagram or Spotify. Follow [Meta's Platform Terms](https://developers.facebook.com/terms/) when you use it.

---

## For developers

```
src/ig_wrapped_fetch.py   fetcher (requests + standard library)
src/render_cards.py       saves each card as a PNG through headless Chrome/Edge
src/follow_card.py        "Accounts you should follow" card (Business Discovery API)
wrapped/                  the cards: plain HTML/CSS/JS, no build step
tests/                    offline tests with a fake HTTP session
```

- Tests: `python -m unittest discover -s tests -v`. They never touch the network or need a token.
- Graph API version: `v23.0` by default, override with `--api-version` or `API_VERSION`. Per-post metrics: `reach, saved, shares, views, total_interactions` (`impressions` and `plays` were retired in 2025). All of them are asked for in one call. If one isn't supported for a post type, the script asks for each one separately and keeps the rest.
- Cards are sized in container query units, so they render the same at any size. Portrait mode (`?size=portrait` in export mode) tightens dense blocks so every card keeps the same margins at 4:5.

License: [MIT](LICENSE).
