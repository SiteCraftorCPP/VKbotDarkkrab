import os
from dotenv import load_dotenv

load_dotenv()

ADMIN_ID = int(os.getenv('ADMIN_ID', '0'))
PRIMARY_TOKEN = os.getenv('PRIMARY_TOKEN', '')

# Для страницы «Добавить в беседу» (заказчик подставляет свои)
VK_APP_ID = os.getenv('VK_APP_ID', '')
VK_GROUP_ID = os.getenv('VK_GROUP_ID', '')
SITE_URL = os.getenv('SITE_URL', '').rstrip('/')
