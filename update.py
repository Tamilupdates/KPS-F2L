import logging
import os
import shutil
import tempfile
from os import getenv, path as opath
from subprocess import run as srun

from dotenv import load_dotenv
from requests import get as rget

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def _is_writable_dir(directory: str = ".") -> bool:
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".write-probe-", delete=True):
            return True
    except OSError:
        return False


def _is_enabled(value: str) -> bool:
    return value.strip().lower() not in ("0", "false", "no", "off")


# Preserve explicit process-level SELF_UPDATE_ENABLED (e.g. Docker ENV SELF_UPDATE_ENABLED=0)
# before loading config.env with override=True.
_env_self_update = getenv("SELF_UPDATE_ENABLED")

CONFIG_FILE_URL = getenv("CONFIG_FILE_URL")
if CONFIG_FILE_URL:
    if not _is_writable_dir("."):
        logger.warning("Working directory is read-only; skipping CONFIG_FILE_URL download")
    else:
        try:
            res = rget(CONFIG_FILE_URL, timeout=(10, 30))
            if res.status_code == 200:
                with open("config.env", "wb+") as f:
                    f.write(res.content)
                logger.info("config.env downloaded successfully")
            else:
                logger.error(f"Failed to download config.env: {res.status_code}")
        except Exception as e:
            logger.error(f"Error downloading CONFIG_FILE_URL: {e}")
else:
    logger.warning("CONFIG_FILE_URL not set, skipping config download")

load_dotenv("config.env", override=True)

UPSTREAM_REPO = (getenv("UPSTREAM_REPO") or "").strip()
UPSTREAM_BRANCH = (getenv("UPSTREAM_BRANCH") or "main").strip() or "main"
_self_update_raw = (
    _env_self_update
    if _env_self_update is not None and _env_self_update.strip() != ""
    else getenv("SELF_UPDATE_ENABLED", "1")
)
SELF_UPDATE_ENABLED = _is_enabled(_self_update_raw)

if UPSTREAM_REPO and not SELF_UPDATE_ENABLED:
    logger.info("Self-update disabled (SELF_UPDATE_ENABLED=0); skipping UPSTREAM_REPO update")
elif UPSTREAM_REPO and not _is_writable_dir("."):
    logger.warning(
        f"Skipping UPSTREAM_REPO update because '{os.getcwd()}' is not writable "
        f"(running as uid={os.getuid() if hasattr(os, 'getuid') else 'n/a'})."
    )
elif UPSTREAM_REPO and SELF_UPDATE_ENABLED:
    backup_dir = tempfile.mkdtemp(prefix="kps-config-bak-")
    config_backup = opath.join(backup_dir, "config.env")
    had_config = opath.exists("config.env")

    try:
        if had_config:
            shutil.copy2("config.env", config_backup)

        if opath.exists(".git"):
            shutil.rmtree(".git")

        steps = [
            ["git", "init", "-q"],
            ["git", "config", "user.email", "kps@update.local"],
            ["git", "config", "user.name", "KPS"],
            ["git", "remote", "add", "origin", UPSTREAM_REPO],
            ["git", "fetch", "origin", UPSTREAM_BRANCH, "-q"],
            ["git", "reset", "--hard", f"origin/{UPSTREAM_BRANCH}", "-q"],
        ]

        ok = True
        for cmd in steps:
            result = srun(cmd)
            if result.returncode != 0:
                ok = False
                break

        if ok:
            logger.info("Successfully updated with latest commit from UPSTREAM_REPO")
        else:
            logger.error("Something went wrong while updating, check UPSTREAM_REPO if valid or not!")
    except Exception as e:
        logger.error(f"Error while updating from UPSTREAM_REPO: {e}")
    finally:
        if had_config and opath.exists(config_backup):
            try:
                shutil.copy2(config_backup, "config.env")
            except OSError as e:
                logger.warning(f"Could not restore config.env: {e}")
        shutil.rmtree(backup_dir, ignore_errors=True)
