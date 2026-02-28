"""
Сервер страницы «Добавить в беседу». Читает VK_APP_ID, VK_GROUP_ID, SITE_URL из .env.
Запуск: python web_server.py
Nginx проксирует /bot-add/ на этот порт (по умолчанию 5000).
"""
import os
from flask import Flask

app = Flask(__name__)

# Загружаем .env из корня проекта (рядом с main.py)
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

VK_APP_ID = os.getenv('VK_APP_ID', '')
VK_GROUP_ID = os.getenv('VK_GROUP_ID', '')
SITE_URL = os.getenv('SITE_URL', '').rstrip('/')

PORT = int(os.getenv('WEB_SERVER_PORT', '5000'))

HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Добавить бота в беседу</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background: linear-gradient(145deg, #0f0f1a 0%, #1a1a2e 50%, #16213e 100%);
      color: #e8e8e8;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 24px;
      text-align: center;
    }
    .card {
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 16px;
      padding: 2.5rem;
      max-width: 400px;
      box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
    }
    h1 { font-size: 1.5rem; font-weight: 600; margin-bottom: 0.75rem; letter-spacing: -0.02em; }
    .sub { color: #94a3b8; font-size: 0.95rem; line-height: 1.5; margin-bottom: 2rem; }
    .features { list-style: none; margin-bottom: 2rem; text-align: left; }
    .features li { padding: 0.6rem 0; padding-left: 2rem; position: relative; color: #cbd5e1; font-size: 0.9rem; }
    .features li::before { content: "✓"; position: absolute; left: 0; color: #22c55e; font-weight: bold; font-size: 1rem; }
    .btn {
      display: inline-block; width: 100%; padding: 14px 24px; background: #2563eb; color: #fff;
      text-decoration: none; border-radius: 10px; font-weight: 600; font-size: 1.05rem;
      transition: background 0.2s; margin-bottom: 1rem;
    }
    .btn:hover { background: #1d4ed8; }
    .btn:disabled, .btn.muted { background: #475569; cursor: not-allowed; pointer-events: none; }
    .hint { font-size: 0.8rem; color: #64748b; line-height: 1.4; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Чат-бот для бесед</h1>
    <p class="sub">Добавьте бота в беседу — он начнёт работать сразу</p>
    <ul class="features">
      <li>Модерация сообщений</li>
      <li>Рассылка по всем беседам</li>
      <li>Один бот — все ваши чаты</li>
    </ul>
    <a class="btn" href="{{ community_url }}" target="_blank" rel="noopener">Добавить в беседу</a>
    <p class="hint">Откроется страница сообщества — нажмите там «Добавить в беседу» и выберите чат</p>
  </div>
</body>
</html>
'''

HTML_NO_CONFIG = '''<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Настройка</title>
  <style>
    body { font-family: sans-serif; max-width: 500px; margin: 2rem auto; padding: 1rem; background: #1a1a2e; color: #e8e8e8; }
    .err { background: rgba(239,68,68,0.2); border: 1px solid #ef4444; padding: 1rem; border-radius: 8px; color: #fca5a5; }
    code { background: #334155; padding: 2px 6px; border-radius: 4px; }
  </style>
</head>
<body>
  <div class="err">
    В .env не заданы VK_GROUP_ID (и при необходимости VK_APP_ID, SITE_URL). Заполните их и перезапустите сервер.
  </div>
</body>
</html>
'''


@app.route('/')
@app.route('/bot-add/')
def bot_add():
    if not VK_GROUP_ID:
        return HTML_NO_CONFIG, 503
    community_url = f'https://vk.com/public{VK_GROUP_ID}'
    html = HTML_TEMPLATE.replace('{{ community_url }}', community_url)
    return html


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=PORT, debug=False)
