# SmartTube Web

An ad-free, SmartTube-style YouTube app for iPhone. Like SmartTube: no account, no API key, no setup.

- **Search** any YouTube video.
- **Watch ad-free** in the iPhone's own video player (full screen, picture-in-picture, AirPlay).
- **Follow** channels. Tap *Follow* under a video; **Home** then shows their newest videos.
  Your follows are saved on your phone.

## Why it runs on your own computer

YouTube blocks ad-free players that run on cloud servers (Vercel, AWS, etc.): it answers
"Sign in to confirm you're not a bot". Home internet isn't blocked, so this app runs on a
computer at your home and your iPhone opens it. That is the same reason SmartTube runs on
the TV itself.

## Easiest: as a Home Assistant add-on

If you have Home Assistant (Home Assistant OS or Supervised), it runs there, always on:

1. In Home Assistant go to **Settings → Add-ons → Add-on Store**.
2. Top-right **⋮ → Repositories**, paste
   `https://github.com/kavgoat/test#claude/cool-fermi-pciw05` and tap **Add**.
3. Find **SmartTube Web** in the store (refresh the page if it isn't there yet), tap **Install**,
   then **Start**. Turn on **Show in sidebar**.
4. Open **SmartTube** from the sidebar: it works anywhere you can open Home Assistant
   (the Home Assistant iPhone app, Nabu Casa, Tailscale). On home Wi-Fi you can also open
   `http://<home-assistant-ip>:8000` in Safari and **Add to Home Screen**.

It updates yt-dlp each time the add-on starts, so if videos stop playing, restart it.

## Or on a computer

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/); on Windows tick
"Add python.exe to PATH" when installing).

- **Windows:** double-click `start-windows.bat`
- **Mac:** double-click `start-mac.command` (first time: right-click, then *Open*)
- **Linux / by hand:** `pip install -r requirements.txt` then `python app.py`

It prints the address to open on your iPhone, like `http://192.168.1.20:8000`.

## Put it on your iPhone

1. Connect the iPhone to the same Wi-Fi and open that address in **Safari**.
2. Tap **Share**, then **Add to Home Screen**. It now opens full screen like an app.

**Away from home:** install the free [Tailscale](https://tailscale.com) app on the computer and
the iPhone, sign in to both with the same account, then open `http://<computer-name>:8000` (or
the computer's Tailscale IP shown in the Tailscale app).

Keep the computer on and the app running while you watch. Video passes through it.

## If videos stop playing

- YouTube changes often: update yt-dlp by running the start script again (it updates itself),
  or `pip install -U yt-dlp`.
- If you see "prove it is not a bot", wait a while. Installing [Deno](https://deno.com) also helps
  yt-dlp a lot. Last resort: export YouTube cookies to `cookies.txt` next to `app.py`
  ([how](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies)).
  Use a spare Google account for this, not your main one.

## Optional: show your YouTube subscriptions on Home

Not needed; skip it unless you want it. With a free Google Cloud key you can sign in with your
Google account, and Home shows your real YouTube subscriptions instead of in-app follows.

1. At [console.cloud.google.com](https://console.cloud.google.com) create a project, enable
   **YouTube Data API v3**, set up the OAuth consent screen (External) and press **Publish app**
   (otherwise you are signed out every 7 days).
2. Create credentials, **OAuth client ID**, type **Web application**. Authorised redirect URI:
   `https://<your address>/auth/callback`. Google only accepts `https` addresses or `localhost`,
   so for the iPhone use Tailscale's HTTPS: run `tailscale serve --bg 8000` and use the
   `https://<computer>.<tailnet>.ts.net` address it gives.
3. Make a file called `.env` next to `app.py`:
   ```
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   PUBLIC_URL=https://<computer>.<tailnet>.ts.net
   ```
4. Restart the app. A **Sign in** button appears at the top.
