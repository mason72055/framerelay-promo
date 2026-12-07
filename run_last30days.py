"""Run last30days research topics from a request file (GitHub Actions only).

Request file (.github/l30-request.json):
{
  "id": "2026-12-13",
  "topics": [
    {"topic": "faceless TikTok side hustles", "hashtags": "sidehustle,faceless"}
  ]
}
Writes previews/l30/<id>/<n>.txt (compact output) and previews/l30/<id>/status.json.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

L30 = "/tmp/l30/skills/last30days/scripts/last30days.py"


def main(req_path: str) -> None:
    req = json.loads(Path(req_path).read_text())
    rid = re.sub(r"[^A-Za-z0-9_-]", "-", str(req.get("id") or time.strftime("%Y-%m-%d")))
    out = Path("previews/l30") / rid
    out.mkdir(parents=True, exist_ok=True)
    has_key = bool(os.environ.get("SCRAPECREATORS_API_KEY"))
    status = {"id": rid, "tiktok_key": has_key, "topics": []}
    for n, t in enumerate(req.get("topics", [])[:3], 1):
        topic = str(t["topic"])[:200]
        search = "tiktok,reddit,youtube" if has_key else "reddit,youtube"
        cmd = [sys.executable, "-I", L30, "--research-only", "--quick", "--emit", "compact",
               "--no-browser-cookies", "--max-per-source", "10", "--search", search]
        if has_key and t.get("hashtags"):
            cmd += ["--tiktok-hashtags", str(t["hashtags"])[:200]]
        cmd.append(topic)
        env = dict(os.environ, LAST30DAYS_ALLOW_ENGINE_PLAN="1")
        if has_key:
            env["INCLUDE_SOURCES"] = "tiktok,tiktok_comments,youtube_comments"
        start = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=env)
            text, code = p.stdout, p.returncode
            err = p.stderr[-3000:]
        except subprocess.TimeoutExpired:
            text, code, err = "", -1, "timeout after 900s"
        (out / f"{n}.txt").write_text(text or "(no output)")
        if err:
            (out / f"{n}.stderr.txt").write_text(err)
        status["topics"].append({"n": n, "topic": topic, "exit": code,
                                 "chars": len(text), "seconds": round(time.time() - start)})
    (out / "status.json").write_text(json.dumps(status, indent=2))
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
