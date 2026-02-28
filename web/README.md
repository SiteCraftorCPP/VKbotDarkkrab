# Страница «Добавить в беседу»

Все данные берутся из **.env** (заказчик меняет домен, приложение, сообщество там).

## Переменные в .env

| Переменная    | Описание |
|---------------|----------|
| SITE_URL      | Базовый URL сайта, например `https://salesengineering.ru` |
| VK_APP_ID     | ID приложения ВК (настройки приложения) |
| VK_GROUP_ID   | ID сообщества ВК (из адреса группы: vk.com/public**123** → 123) |
| WEB_SERVER_PORT | Порт сервера страницы (по умолчанию 5000) |

## Запуск

```bash
python web_server.py
```

Сервер слушает 0.0.0.0:5000. Для продакшена запускать в screen/tmux или через systemd.

## Nginx

Проксировать путь `/bot-add/` на этот сервер:

```nginx
location /bot-add/ {
    proxy_pass http://127.0.0.1:5000/bot-add/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

## Ссылка для VK-приложения

В настройках приложения ВК в поле URL указать:

`https://ваш-домен.ru/bot-add/`

(домен задаётся в SITE_URL в .env)

## Ссылка «Добавить в чат» для пользователей

Формат: `https://vk.com/app{VK_APP_ID}_{-VK_GROUP_ID}`

Значения подставляются из .env.
