from os import path as opath, getenv, rename
from subprocess import run as srun
from requests import get as rget
from dotenv import load_dotenv
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

CONFIG_FILE_URL = getenv('CONFIG_FILE_URL')
if CONFIG_FILE_URL:
    try:
        res = rget(CONFIG_FILE_URL)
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
UPSTREAM_BRANCH = getenv('UPSTREAM_BRANCH')

if UPSTREAM_REPO:
    config_backup = '/tmp/config.env.tmp'
    
    try:
        if opath.exists('config.env'):
            rename('config.env', config_backup)
        
        if opath.exists('.git'):
            srun(["rm", "-rf", ".git"])
        
        git_commands = (
            f"git init -q && "
            f"git config --global user.email kps@update.local && "
            f"git config --global user.name KPS && "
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
            rename(config_backup, 'config.env')