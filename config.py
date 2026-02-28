import os
from dotenv import load_dotenv

load_dotenv()

ADMIN_ID = int(os.getenv('ADMIN_ID', '0'))
PRIMARY_TOKEN = os.getenv('PRIMARY_TOKEN', '')
