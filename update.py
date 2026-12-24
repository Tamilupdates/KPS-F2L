import logging
import os
import re
import shutil
import tempfile
from os import getenv, path as opath
from subprocess import run as srun

from dotenv import load_dotenv
from requests import get as rget

logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def _redact_url_creds(text: str) -> str:
    return re.sub(r'(https?://)[^@\s/]+@', r'\1***@', text or '')


CONFIG_FILE_URL = getenv('CONFIG_FILE_URL')
if CONFIG_FILE_URL:
    try:
        res = rget(CONFIG_FILE_URL, timeout=15)
        if res.status_code == 200:
            with open('config.env', 'wb+') as f:
                f.write(res.content)
            logger.info('config.env downloaded successfully')
        else:
            logger.error(f'Failed to download config.env: {res.status_code}')
    except Exception as e:
        logger.error(f'Error downloading CONFIG_FILE_URL: {e}')
else:
    logger.warning('CONFIG_FILE_URL not set, skipping config download')

env_upstream_repo = (getenv('UPSTREAM_REPO') or '').strip()
env_upstream_branch = (getenv('UPSTREAM_BRANCH') or '').strip()

load_dotenv('config.env', override=True)

UPSTREAM_REPO = env_upstream_repo or (getenv('UPSTREAM_REPO') or '').strip()
UPSTREAM_BRANCH = env_upstream_branch or (getenv('UPSTREAM_BRANCH') or 'main').strip() or 'main'
SELF_UPDATE_ENABLED = getenv('SELF_UPDATE_ENABLED', '1').strip().lower() not in ('0', 'false', 'no', 'off')

if UPSTREAM_REPO and SELF_UPDATE_ENABLED:
    if not os.access(os.getcwd(), os.W_OK):
        logger.error(
            f'Current directory {os.getcwd()} is not writable; cannot update from UPSTREAM_REPO. '
            'Ensure /app is owned by the container user (chown 10001:10001 /app).'
        )
    else:
        backup_dir = tempfile.mkdtemp(prefix='kps-config-')
        config_backup = opath.join(backup_dir, 'config.env')
        try:
            if opath.exists('config.env'):
                shutil.move('config.env', config_backup)

            if opath.exists('.git'):
                shutil.rmtree('.git', ignore_errors=True)

            steps = (
                ['git', 'init', '-q'],
                ['git', 'remote', 'add', 'origin', UPSTREAM_REPO],
                ['git', 'fetch', '--depth=1', 'origin', UPSTREAM_BRANCH, '-q'],
                ['git', 'reset', '--hard', 'FETCH_HEAD', '-q'],
            )
            ok = True
            for cmd in steps:
                result = srun(cmd, capture_output=True, text=True)
                if result.returncode != 0:
                    ok = False
                    detail = _redact_url_creds((result.stderr or result.stdout or '').strip())
                    if detail:
                        logger.error(detail)
                    break

            if ok:
                logger.info('Successfully updated with latest commit from UPSTREAM_REPO')
            else:
                logger.error('Something went wrong while updating, check UPSTREAM_REPO and UPSTREAM_BRANCH!')
        except Exception as e:
            logger.error(f'Error updating from UPSTREAM_REPO: {_redact_url_creds(str(e))}')
        finally:
            if opath.exists(config_backup):
                shutil.move(config_backup, 'config.env')
            shutil.rmtree(backup_dir, ignore_errors=True)
