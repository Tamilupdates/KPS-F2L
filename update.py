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
    format='%(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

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

load_dotenv('config.env', override=True)

UPSTREAM_REPO = getenv('UPSTREAM_REPO')
UPSTREAM_BRANCH = getenv('UPSTREAM_BRANCH') or 'main'

if UPSTREAM_REPO:
    config_backup = os.path.join(tempfile.gettempdir(), 'config.env.tmp')

    try:
        if opath.exists('config.env'):
            shutil.move('config.env', config_backup)

        if opath.exists('.git'):
            shutil.rmtree('.git', ignore_errors=True)

        git_commands = (
            f"git init -q && "
            f"git config user.email kps@update.local && "
            f"git config user.name KPS && "
            f"git add . && "
            f"git commit -sm update -q && "
            f"git remote add origin {UPSTREAM_REPO} && "
            f"git fetch origin -q && "
            f"git reset --hard origin/{UPSTREAM_BRANCH} -q"
        )

        result = srun(git_commands, shell=True)

        if result.returncode == 0:
            logger.info('Successfully updated with latest commit from UPSTREAM_REPO')
        else:
            logger.error('Something went wrong while updating, check UPSTREAM_REPO if valid or not!')

    finally:
        if opath.exists(config_backup):
            shutil.move(config_backup, 'config.env')
