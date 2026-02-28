# Systemd-сервисы

Подставьте свой путь и пользователя, если не `root` и не `/root/VKbotDarkkrab`.

## Установка

```bash
sudo cp vkbot.service /etc/systemd/system/
sudo cp vkbot-web.service /etc/systemd/system/
sudo systemctl daemon-reload
```

## Включить автозапуск

```bash
sudo systemctl enable vkbot
sudo systemctl enable vkbot-web
```

## Запуск / перезапуск / остановка

```bash
sudo systemctl start vkbot
sudo systemctl start vkbot-web

sudo systemctl restart vkbot
sudo systemctl restart vkbot-web

sudo systemctl stop vkbot
sudo systemctl stop vkbot-web
```

## Статус и логи

```bash
sudo systemctl status vkbot
sudo systemctl status vkbot-web

sudo journalctl -u vkbot -f
sudo journalctl -u vkbot-web -f
```

## Если проект не в /root/VKbotDarkkrab

Отредактируйте пути в файлах `*.service` (WorkingDirectory, ExecStart, Environment=PATH).
