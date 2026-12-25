"""Run only the two user-authorized extra Dec 26 batches through pipeline.publish."""
import argparse
from datetime import datetime
import hashlib
import os
import subprocess
import shutil
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

import pipeline as p

DATE = "2026-12-26"
HOURS = {"test-080000": 8, "test-090000": 9}


def verify(root, batch, ids):
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    if now.date().isoformat() != DATE or now.hour != HOURS[batch]:
        raise ValueError("Outside the authorized Shanghai hour")
    cfg = p.read_json(root / "config/workflow.json")
    pauses = p.read_json(root / "config/account-pauses.json")["accounts"]
    day = p.batch_directory(root, DATE, batch)
    auth = p.read_json(day / "authorization.json")
    expected = {p.article_id(DATE, batch, g, platform): p.account_id(platform, g)
                for g in "ABCD" for platform in ("csdn", "tencent-cloud", "zhihu")
                if not (g == "D" and platform == "zhihu")}
    allowed = {k for k, v in expected.items() if v != "zhihu_a"}
    if (cfg["production_enabled"] is not False or cfg["authorized_test_batch"] is not None
            or not all(cfg[k] is True for k in ("history_migrated", "legacy_schedules_cut_over",
                                               "cloud_schedule_verified", "cloud_ssh_verified"))
            or auth["date"] != DATE or auth["batch"] != batch or not auth["final_submission"] is True
            or sorted(allowed) != auth["allowed_ids"] or not ids or len(set(ids)) != len(ids)
            or not set(ids) <= allowed or any(pauses.get(expected[i], {}).get("publication_blocked") for i in ids)):
        raise ValueError("Outside extra batch authorization")
    for name in ("plan.json", "inputs.json", "articles.json", "quality-review.json"):
        if hashlib.sha256((day/name).read_bytes()).hexdigest() != auth["sha256"][name]:
            raise ValueError("Extra batch changed: " + name)
    articles = p.validate_articles(p.read_json(day/"plan.json"), p.read_json(day/"articles.json"))
    if {a["article_id"]: a["account_id"] for a in articles} != expected or any(
            a["slot"] != batch or p.article_id(DATE,batch,a["group"],a["platform"]) != a["article_id"]
            for a in articles):
        raise ValueError("Extra batch routing mismatch")
    p.verify_content_review(root, day, DATE, articles)
    return cfg


def ready(aid, receipt):
    result = receipt.get("result", {})
    status = receipt.get("status")
    return (receipt.get("article_id") == aid
            and result.get("final_button_clicked") is False
            and (status == "ready_to_publish"
                 or (aid.endswith("_zhihu") and status == "publish_controls_validated"
                     and result.get("publish_session_settings_verified") is True)))


def publish(batch, ids, commit=False):
    # Keep the global workflow and recurring authorization unchanged. Each
    # invocation gets a separate, expiring one-batch workflow and real receipts.
    root = p.ROOT
    cfg = verify(root, batch, ids)
    required = {"HOST": "100.119.224.76", "USER": "ubuntu", "PORT": "22",
                "USE_VPN_PROXY": "true", "HOST_KEY_ALIAS": "111.229.157.34"}
    if any(os.getenv("PUBLISH_SSH_"+k) != v for k,v in required.items()):
        raise ValueError("Unexpected SSH destination or proxy configuration")
    if not shutil.which("socat"):
        raise ValueError("Configure the saved socat on PATH before starting")
    with p.ssh_files() as (_, known):
        match = subprocess.run(["ssh-keygen","-F",required["HOST_KEY_ALIAS"],"-f",known],
                               capture_output=True,text=True,check=True)
        pins = [row.split()[1:3] for row in match.stdout.splitlines() if row and not row.startswith("#")]
        if pins != [["ssh-ed25519","AAAAC3NzaC1lZDI1NTE5AAAAIF/f1BVbTXeowVuTRLH8CZKun6IzHFUftHjtlmIxmUkc"]]:
            raise ValueError("Host key mismatch")
    day = p.batch_directory(root, DATE, batch)
    for aid in ids:
        file = day/"receipts"/(aid+".json")
        if (day/"final-receipts"/file.name).exists() or (day/"attempts"/(aid+".commit")).exists():
            raise ValueError("Prior attempt, query only")
        if commit:
            if (not (day/"attempts"/(aid+".preflight")).is_file()
                    or not file.is_file() or not ready(aid, p.read_json(file))):
                raise ValueError("No matching ready preflight")
        elif file.exists():
            raise ValueError("Existing receipt, query only")
    (day/"attempts").mkdir(exist_ok=True)
    for aid in ids:
        stamp = day/"attempts"/(aid+(".commit" if commit else ".preflight"))
        with stamp.open("x") as fp:
            fp.write(datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()+"\n")
    with TemporaryDirectory() as tmp:
        view = Path(tmp)
        for name in ("output", "scripts", "evidence", "data"):
            (view/name).symlink_to(root/name, target_is_directory=True)
        cfg["authorized_test_batch"] = {"date": DATE, "batch": batch}
        p.write_json(view/"config/workflow.json", cfg)
        (view/"config/account-pauses.json").symlink_to(root/"config/account-pauses.json")
        return p.publish(view, DATE, batch, commit=commit, batch=batch, article_ids=ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True, choices=HOURS)
    parser.add_argument("--article-id", required=True, action="append")
    parser.add_argument("--commit", action="store_true")
    args = parser.parse_args()
    print(json.dumps(publish(args.batch, args.article_id, args.commit), ensure_ascii=False))
