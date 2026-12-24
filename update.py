from shutil import copy2 as copy, make_archive as archive, rmtree, which
from os import path as ospath, getenv
import sys
from subprocess import run as srun
from requests import get as rget
from logging import Formatter, basicConfig, INFO as log_info, getLogger
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from time import sleep
from zipfile import ZipFile as zfile
from io import BytesIO


# 1. Configure logging with Indian Standard Time (IST) and AM/PM format
def ist_time_converter(*args):
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist_tz).timetuple()


Formatter.converter = ist_time_converter
basicConfig(
    level=log_info,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='[%d-%m-%Y] (%I:%M:%S %p)'
)
logger = getLogger(__name__)


def parse_github_url(url):
    """Parse a GitHub URL or 'owner/repo' string into (username, reponame, branch)."""
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    parsed_url = urlparse(url)

    path_parts = [p for p in parsed_url.path.split("/") if p]

    username = None
    reponame = None
    branch = None

    if "github.com" in parsed_url.netloc:
        if len(path_parts) >= 2:
            username = path_parts[0]
            reponame = path_parts[1]
            if len(path_parts) >= 4 and path_parts[2] == "tree":
                branch = "/".join(path_parts[3:])
    else:
        if len(path_parts) >= 2:
            if "tree" in path_parts:
                idx = path_parts.index("tree")
                if idx >= 2 and len(path_parts) > idx + 1:
                    username = path_parts[idx - 2]
                    reponame = path_parts[idx - 1]
                    branch = "/".join(path_parts[idx + 1:])
            else:
                username = path_parts[-2]
                reponame = path_parts[-1]

    return username, reponame, branch


# 2. Repo management and synchronization tasks (supports GITHUB or REPO, BRANCH, TOKEN)
REPO = (getenv('GITHUB') or getenv('REPO') or '').strip()
BRANCH = (getenv('BRANCH') or '').strip()
TOKEN = (getenv('TOKEN') or getenv('GITHUB_TOKEN') or '').strip()

if REPO:
    config_filename = "config.env"
    config_backup = "/tmp/config.env.sync.bak"
    try:
        if ospath.exists(config_filename):
            copy(config_filename, config_backup)
            logger.info(f'Temporarily backed up {config_filename}')

        if ospath.exists('.git'):
            rmtree('.git', ignore_errors=True)

        username, reponame, branchname = parse_github_url(REPO)
        if not username or not reponame:
            raise ValueError(f"Could not parse GitHub owner/repo from '{REPO}'")

        branch = BRANCH or branchname or 'main'
        logger.info(f"Syncing GitHub repo {username}/{reponame} (branch: {branch})")

        if TOKEN:
            logger.info("Using TOKEN for GitHub authentication.")
            repo_url = f"https://{username}:{TOKEN}@github.com/{username}/{reponame}.git"
        else:
            repo_url = f"https://github.com/{username}/{reponame}.git"

        steps = [
            ["git", "init", "-q"],
            ["git", "config", "user.email", "kps@update.local"],
            ["git", "config", "user.name", "KPS"],
            ["git", "add", "."],
            ["git", "commit", "-sm", "update", "--allow-empty", "-q"],
            ["git", "remote", "add", "origin", repo_url],
            ["git", "fetch", "origin", branch, "-q"],
            ["git", "reset", "--hard", f"origin/{branch}", "-q"],
        ]

        sync_ok = True
        for cmd in steps:
            res = srun(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                sync_ok = False
                # Fallback to 'master' if no explicit branch was given and 'main' failed
                if cmd[1] == "fetch" and not BRANCH and not branchname and branch == "main":
                    logger.warning("Branch 'main' fetch failed, retrying with 'master'...")
                    branch = "master"
                    if srun(["git", "fetch", "origin", branch, "-q"], capture_output=True, text=True).returncode == 0:
                        if srun(["git", "reset", "--hard", f"origin/{branch}", "-q"], capture_output=True, text=True).returncode == 0:
                            sync_ok = True
                            break
                logger.error(f"Git sync failed at '{cmd[0]} {cmd[1]}' (code {res.returncode})")
                break

        if sync_ok:
            logger.info(f"Successfully updated with latest commit from {username}/{reponame} ({branch})")
        else:
            logger.error("Something went wrong while updating, check GITHUB/REPO, BRANCH, and TOKEN!")

        UPSTREAM_REPO = f"https://github.com/{username}/{reponame}"
        UPSTREAM_BRANCH = branch

    except Exception as git_err:
        logger.error(f'Error handling repository sync: {git_err}')

    finally:
        if ospath.exists(config_backup):
            copy(config_backup, config_filename)
            logger.info(f'Restored {config_filename} back to local workspace')


# 3. Attempt ZIP download, backup target directory, and extraction with up to 10 retries
ZIP_FILE_URL = getenv('ZIP_FILE_URL')

if ZIP_FILE_URL:
    try:
        max_retries = 10
        zip_success = False

        for attempt in range(1, max_retries + 1):
            try:
                logger.info(f'[ZIP] Attempt {attempt}/{max_retries} to download ZIP file...')
                res = rget(ZIP_FILE_URL, timeout=30)

                if res.status_code == 200:
                    try:
                        dir_backup_target = '/tmp/backup'
                        archive(dir_backup_target, 'zip', '.')
                        logger.info(f'Existing directory safely backed up to {dir_backup_target}.zip')
                    except Exception as backup_err:
                        logger.warning(f'Could not backup existing directory: {backup_err}')

                    with zfile(BytesIO(res.content)) as zf:
                        zf.extractall('.')
                    logger.info('ZIP file downloaded and extracted successfully')
                    zip_success = True
                    break
                else:
                    logger.error(f'[ZIP] Attempt {attempt} failed with status code: {res.status_code}')
            except Exception as req_err:
                logger.error(f'[ZIP] Attempt {attempt} encountered an error: {req_err}')

            if attempt < max_retries:
                sleep(3)

        if not zip_success:
            logger.critical('Failed to download and extract ZIP file after 10 attempts.')
    except Exception as e:
        logger.error(f'Error processing ZIP_FILE_URL: {e}')
else:
    logger.warning('ZIP_FILE_URL not set, skipping zip download')


# 4. Extract filename, backup existing config, and attempt CONFIG download with up to 10 retries
CONFIG_FILE_URL = getenv('CONFIG_FILE_URL')
config_filename = None

if CONFIG_FILE_URL:
    try:
        parsed_url = urlparse(CONFIG_FILE_URL)
        extracted_filename = ospath.basename(parsed_url.path)

        if extracted_filename:
            max_retries = 10
            download_success = False

            for attempt in range(1, max_retries + 1):
                try:
                    logger.info(f'[Config] Attempt {attempt}/{max_retries} to download config file...')
                    res = rget(CONFIG_FILE_URL, timeout=15)

                    if res.status_code == 200:
                        config_filename = extracted_filename

                        if ospath.exists(config_filename):
                            try:
                                config_dl_backup = f'/tmp/existing_{config_filename}.bak'
                                copy(config_filename, config_dl_backup)
                                logger.info(f'Existing local config file backed up to {config_dl_backup}')
                            except Exception as config_bkp_err:
                                logger.warning(f'Could not backup existing config file: {config_bkp_err}')

                        with open(config_filename, 'wb+') as f:
                            f.write(res.content)
                        logger.info(f'Downloaded successfully as: {config_filename}')
                        download_success = True
                        break
                    else:
                        logger.error(f'[Config] Attempt {attempt} failed with status code: {res.status_code}')
                except Exception as req_err:
                    logger.error(f'[Config] Attempt {attempt} encountered an error: {req_err}')

                if attempt < max_retries:
                    sleep(3)

            if not download_success:
                logger.critical('Failed to download the config file after 10 attempts.')
                config_filename = None
        else:
            logger.error('Could not extract a valid filename from CONFIG_FILE_URL')
    except Exception as e:
        logger.error(f'Error processing CONFIG_FILE_URL: {e}')
        config_filename = None
else:
    logger.warning('CONFIG_FILE_URL not set, skipping config download')


# 5. Only load environment variables if the file is strictly 'config.env'
if config_filename == 'config.env':
    try:
        from dotenv import load_dotenv
        load_dotenv(config_filename, override=True)
        logger.info(f'[Config] load_dotenv successfully loaded from "{config_filename}"')
    except ImportError:
        logger.error("python-dotenv library is missing.")


# 6. Install Python dependencies from requirements.txt using uv
if ospath.exists("requirements.txt"):
    try:
        uv_bin = which("uv")
        if uv_bin:
            cmd = [uv_bin, "pip", "install", "--no-cache", "-r", "requirements.txt"]
            if not getenv("VIRTUAL_ENV"):
                cmd.insert(3, "--system")
        else:
            cmd = [sys.executable, "-m", "pip", "install", "--no-cache-dir", "-r", "requirements.txt"]

        logger.info("Installing dependencies from requirements.txt...")
        dep_res = srun(cmd, capture_output=True, text=True)
        if dep_res.returncode == 0:
            logger.info("Dependencies from requirements.txt installed successfully.")
        else:
            logger.error(f"Failed to install requirements.txt (code {dep_res.returncode}): {dep_res.stderr.strip()}")
    except Exception as dep_err:
        logger.error(f"Error installing requirements.txt: {dep_err}")
