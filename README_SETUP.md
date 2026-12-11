# The Stud League HQ — Phase 3 Setup Guide (No Coding / No Command Line Needed)

## Part 1: Create Your Free GitHub Repo & Turn On Hosting (5 mins)
1. Go to https://github.com and create a free account (or sign in).
2. Click the **+** icon (top-right) -> **New repository**.
   - Repository name: `stud-league-hq`
   - Visibility: **Public** (required for free GitHub Pages; no secrets are stored in files!)
   - Click **Create repository**.
3. On the next screen, click **uploading an existing file**.
4. Unzip `stud_league_hq_phase3.zip` on your computer, then drag-and-drop these items into GitHub:
   - `index.html`
   - `data/` folder
   - `scripts/` folder
   - `.github/` folder (Note: on Mac press `Cmd+Shift+.` or on Windows enable "Hidden items" in File Explorer so you can see `.github`, OR create `.github/workflows/sync.yml` via GitHub's "Add file -> Create new file" button!)
5. Scroll down and click **Commit changes**.
6. Go to **Settings** -> **Pages** (left sidebar):
   - Source: **Deploy from a branch**
   - Branch: **main** / **/(root)** -> click **Save**.
   - Wait ~60 seconds, refresh, and your live link appears: `https://<your-username>.github.io/stud-league-hq/`!

## Part 2: Add Your CBS Session Cookie (So Morning Sync Works)
1. Open `https://studsleague.baseball.cbssports.com` in Chrome while logged in.
2. Press **F12** -> **Network** tab -> refresh the page -> click the first `studsleague.baseball.cbssports.com` request -> scroll to **Request Headers** -> copy the entire **`cookie:`** value.
3. In your GitHub repo: **Settings** -> **Secrets and variables** -> **Actions** -> **New repository secret**:
   - Name: `CBS_COOKIE`
   - Secret: paste your copied cookie -> **Add secret**.
4. Test it! Go to the **Actions** tab -> click **Sync Stud League Data** -> **Run workflow** -> **Run workflow**. Watch it turn green in ~45 seconds!

## Part 3: Enable the Public "Refresh Now" Button (5-Min Global Cooldown)
1. Create a GitHub token: click your GitHub profile picture (top-right) -> **Settings** -> **Developer settings** (bottom of left menu) -> **Personal access tokens** -> **Fine-grained tokens** -> **Generate new token**.
   - Token name: `Stud League Refresh`
   - Repository access: **Only select repositories** -> pick `stud-league-hq`
   - Permissions -> Repository permissions -> **Actions**: set to **Read and write**
   - Click **Generate token** and copy it.
2. Go to https://dash.cloudflare.com (free account):
   - Left menu: **Storage & Databases** -> **KV** -> **Create a namespace** -> name it `stud-cooldown`.
   - Left menu: **Workers & Pages** -> **Create** -> **Create Worker** -> name it `stud-refresh` -> **Deploy** -> **Edit code**.
   - Replace the sample code with `cloudflare-worker/worker.js` -> click **Deploy**.
   - Go to the Worker's **Settings** -> **Bindings** -> **Add** -> **KV Namespace**: Variable name `COOLDOWN_KV`, pick `stud-cooldown`.
   - Still in **Settings** -> **Variables and Secrets** -> add:
     - `GITHUB_TOKEN` (Type: **Secret**) = your copied GitHub token
     - `GITHUB_OWNER` (Type: Text) = your GitHub username
     - `GITHUB_REPO` (Type: Text) = `stud-league-hq`
   - Copy your Worker URL (e.g. `https://stud-refresh.<yourname>.workers.dev`).
3. In GitHub, open `index.html` -> click the pencil (Edit) icon -> find `REFRESH_WORKER_URL: ''` near line 680 -> paste your Worker URL inside the quotes -> click **Commit changes**.

Done! Every morning at 6 AM ET the league auto-syncs, and any owner can click **Refresh** in the header with a global 5-minute cooldown.
