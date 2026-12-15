import os
from pathlib import Path

def publisher_from_environment(root: Path) -> TencentCloudBrowserPublisher:
    profile = Path(
        os.getenv(
            "TENCENT_CLOUD_BROWSER_PROFILE",
            str(root / "data" / "tencent-cloud-browser-profile"),
        )
    )
    if not profile.is_absolute():
        profile = (root / profile).resolve()
    return TencentCloudBrowserPublisher(
        config=TencentCloudBrowserConfig.load(
            platform_directory(root, "tencent-cloud") / "browser.json"
        ),
        profile_dir=profile,
        artifacts_dir=root / "artifacts" / "browser" / "tencent-cloud",
        headless=(
            os.getenv("TENCENT_CLOUD_HEADLESS", "false").lower() == "true"
        ),
        remote_login_enabled=(
            os.getenv("TENCENT_CLOUD_REMOTE_LOGIN", "true").lower()
            == "true"
        ),
    )
