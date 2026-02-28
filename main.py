import logging
import sys
import os

from config import ADMIN_ID
from bot_manager import BotManager


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('bot.log', encoding='utf-8'),
        ],
    )

    if not ADMIN_ID:
        print('ОШИБКА: ADMIN_ID не задан в .env')
        sys.exit(1)

    print(f"Запуск бота...")
    print(f"ADMIN_ID: {ADMIN_ID}")
    print(f"Директория: {os.getcwd()}")
    print("---------------------------------------------------")
    
    manager = BotManager()
    manager.start()


if __name__ == '__main__':
    main()
