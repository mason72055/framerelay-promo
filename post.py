"""Schedules the next unposted promo video through Buffer (TikTok, Instagram Reels, YouTube Shorts).
Videos are posted exactly as committed (showcase videos come from make_before_after.py); no AI voiceover.
Entries marked "hold": true in scripts.json are never posted, not even by a manual run.
Same Buffer API pattern as the streamrecapdaily repo. Safe by default:
  - no BUFFER_API_KEY  -> prints what it WOULD do and exits 0
  - one video per day, scheduled for 6:37 PM Central, never repeats (posted.json)
  - exits non-zero when the queue is empty or a channel fails, so the GitHub run shows as failed
Run:  python post.py [--dry-run] [--force]"""
import json, os, re, sys, pathlib, datetime as dt
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent
CFG = json.loads((ROOT / "scripts.json").read_text())
STATE = ROOT / "posted.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "mason72055/framerelay-promo")
POST_TIME = (18, 37)        # every day, evening Central (owner decision 2026-12-01)
REF = {"tiktok": "tiktok", "instagram": "ig", "youtube": "yt"}   # framerelay.app/?ref=... per platform
PROMO = {"holiday50": ("Holiday deal: half off your first month of a monthly plan with code HOLIDAY50, through Dec 31.",
                       dt.date(2026, 12, 31))}     # mentioned only on videos marked "promo", never after the end date
def _secret(name):
    v = os.environ.get(name, "").strip()
    v = re.sub(r"^(secret|name)\s*:\s*", "", v, flags=re.I).strip()
    return v.split()[-1] if v else v
KEY = _secret("BUFFER_API_KEY")
def q(query, variables=None):
    import requests
    r = requests.post("https://api.buffer.com", json={"query": query, "variables": variables or {}},
                      headers={"Authorization": f"Bearer {KEY}"}, timeout=60)
    data = r.json()
    if "errors" in data: raise RuntimeError(json.dumps(data["errors"])[:500])
    return data["data"]
def channels():
    orgs = q("query { account { organizations { id name } } }")["account"]["organizations"]
    out = []
    for o in orgs:
        out += q("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service isQueuePaused } }", {"o": o["id"]})["channels"]
    return [c for c in out if c["service"] in ("tiktok", "youtube", "instagram") and not c.get("isQueuePaused")]
CREATE = """mutation($input: CreatePostInput!) { createPost(input: $input) {
  ... on PostActionSuccess { post { id dueAt } } ... on MutationError { message } } }"""
def post_text(v, svc, today):
    """Caption for one platform: platform ref link, and the holiday line only while the deal runs."""
    lines = v["caption"].split("\n")
    promo = PROMO.get(v.get("promo", ""))
    if promo and today <= promo[1]:
        lines.insert(1, promo[0])
    text = "\n".join(lines).replace("framerelay.app", f"framerelay.app/?ref={REF.get(svc, svc)}")
    return f"{text}\n\n{CFG['hashtags']}"


def video_path(v):
    return v.get("file") or f"videos/{v['id']}.mp4"


def main():
    if os.environ.get("CHECK_ONLY") == "yes":
        print("Buffer key present:", "yes" if KEY else "NO (secret missing or empty)", "| length:", len(KEY))
        try:
            chs = channels()
            print("Channels this key can post to:", [(c["service"], c["name"]) for c in chs])
        except Exception as e:
            print("CHECK FAILED:", type(e).__name__, str(e)[:400])
        return
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and os.environ.get("CONFIRM_POST") != "post":
        print("Manual run: nothing posted. To really post, type the word post in the 'confirm' box."); return
    dry = "--dry-run" in sys.argv
    now = dt.datetime.now(ZoneInfo("America/Chicago"))
    manual = "--force" in sys.argv or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    posted = json.loads(STATE.read_text()) if STATE.exists() else {}
    if not manual and any(p.get("date") == str(now.date()) for p in posted.values()):
        print("Already posted today. Nothing to do."); return
    todo = [v for v in CFG["videos"] if not v.get("hold") and v["id"] not in posted and (ROOT / video_path(v)).exists()]
    if not todo:
        print("QUEUE EMPTY: no unposted, un-held video left.")
        sys.exit(2)                                   # fails the run so GitHub reports it
    pick = os.environ.get("VIDEO", "").strip()          # manual run of a chosen video: still never a held one
    if pick:
        todo = [x for x in todo if x["id"] == pick]
        if not todo:
            print(f"{pick} is on hold, already posted, or missing. Nothing posted."); return
    v = todo[0]
    rel = video_path(v)                                  # ready-made file; no AI voiceover is ever added
    url = f"https://raw.githubusercontent.com/{REPO}/main/{rel}"
    if dry or not KEY:
        for svc in ("tiktok", "instagram", "youtube"):
            print(f"[{'dry run' if dry else 'no BUFFER_API_KEY'}] {svc}: would schedule {v['id']} -> {url}\n{post_text(v, svc, now.date())}\n")
        return
    due = now.replace(hour=POST_TIME[0], minute=POST_TIME[1], second=0, microsecond=0)
    if due < now + dt.timedelta(minutes=20): due = now + dt.timedelta(minutes=30)
    due_utc = due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    results = []
    for ch in channels():
        svc = ch["service"]
        meta = {"youtube": {"youtube": {"title": v["yt_title"][:100], "privacy": "public", "categoryId": "27", "madeForKids": False, "notifySubscribers": False}},
                "instagram": {"instagram": {"type": "reel", "shouldShareToFeed": True}},
                "tiktok": {"tiktok": {"title": v["caption"][:90]}}}[svc]
        inp = {"channelId": ch["id"], "text": post_text(v, svc, now.date()), "schedulingType": "automatic", "mode": "customScheduled", "dueAt": due_utc,
               "assets": [{"video": {"url": url, "metadata": {"thumbnailOffset": 1000}}}], "metadata": meta}
        try:
            res = q(CREATE, {"input": inp})["createPost"]
            results.append(f"{svc}: {'scheduled ' + due_utc if 'post' in res else 'ERROR ' + res.get('message', '')}")
        except Exception as e:
            results.append(f"{svc}: ERROR {e}")
    print("\n".join(results))
    if any("scheduled" in r for r in results):
        posted[v["id"]] = {"date": str(now.date()), "results": results}
        STATE.write_text(json.dumps(posted, indent=1))
    if any("ERROR" in r for r in results) or not results:
        print("POST FAILED on at least one channel (see above). No automatic retry.")
        sys.exit(3)                                   # fails the run so GitHub reports it
if __name__ == "__main__": main()
