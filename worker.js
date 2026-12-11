/**
 * Cloudflare Worker — Manual "Refresh Now" Trigger with 5-Minute Global Cooldown
 *
 * Bindings to configure in Cloudflare Dashboard (Settings -> Variables & Secrets):
 *   1. KV Namespace Binding: COOLDOWN_KV  (create a free KV namespace named "stud-cooldown")
 *   2. Secret: GITHUB_TOKEN  (GitHub Fine-Grained PAT with Actions: Read & Write on this repo)
 *   3. Variable: GITHUB_OWNER  (your GitHub username)
 *   4. Variable: GITHUB_REPO   (e.g. "stud-league-hq")
 */
const COOLDOWN_SEC = 300; // 5 minutes global cooldown across all 18 owners

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }
    if (request.method !== "POST") {
      return jsonResp({ error: "Use POST /refresh" }, 405);
    }

    const nowSec = Math.floor(Date.now() / 1000);
    const lastStr = await env.COOLDOWN_KV.get("last_refresh_sec");
    const lastSec = lastStr ? parseInt(lastStr, 10) : 0;
    const elapsed = nowSec - lastSec;

    if (elapsed < COOLDOWN_SEC) {
      return jsonResp(
        { status: "cooldown", retryAfter: COOLDOWN_SEC - elapsed },
        429
      );
    }

    // Lock cooldown immediately so two owners clicking at once can't double-trigger
    await env.COOLDOWN_KV.put("last_refresh_sec", String(nowSec));

    const ghUrl = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/actions/workflows/sync.yml/dispatches`;
    const ghRes = await fetch(ghUrl, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
        "Accept": "application/vnd.github+json",
        "User-Agent": "StudLeagueHQ-Worker",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main" }),
    });

    if (!ghRes.ok) {
      const errText = await ghRes.text();
      return jsonResp({ error: `GitHub API ${ghRes.status}: ${errText}` }, 502);
    }

    return jsonResp({ status: "triggered", cooldownSec: COOLDOWN_SEC }, 202);
  },
};

function jsonResp(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json", ...CORS_HEADERS },
  });
}
