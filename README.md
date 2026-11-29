# Покровка.Театр — админпанель и API

Серверная часть Telegram Mini App «Покровка.Театр»: административная панель,
PostgreSQL, публичный API афиши, загрузка изображений и сбор аналитики.

Mini App находится в отдельном репозитории:
[`PokrovskyTheater_bot`](https://github.com/Fr3mann/PokrovskyTheater_bot),
ветка `develop`.

## Возможности

- управление спектаклями, сеансами и персоналом через Django Admin;
- автоматическая генерация ID спектаклей и сеансов;
- актёры, постановщики и авторы как отдельные персоны с фотографиями;
- загрузка JPG/PNG/WebP и автоматическая конвертация в WebP;
- проверка пропорций постера 16:9;
- цены в рублях с копейками и запретом отрицательных значений;
- билетные ссылки только по HTTPS и на разрешённых доменах Мосбилета;
- публичный `GET /api/shows/` с CORS, кэшированием и rate limiting;
- приём Telegram-событий с проверкой подписи `initData`;
- отчёты аналитики для сотрудников админки;
- Docker Compose с PostgreSQL, автоматическими миграциями и постоянными volumes;
- 47 автоматических тестов.

## Стек

- Python 3.12;
- Django 5.2.8;
- Django REST Framework 3.16;
- PostgreSQL 16;
- Pillow;
- Gunicorn и WhiteNoise;
- Docker и Docker Compose.

## Структура проекта

```text
.
├── docker-compose.yml
├── .env.example
└── backend/
    ├── Dockerfile
    ├── entrypoint.sh
    ├── requirements.txt
    ├── manage.py
    ├── config/
    │   ├── settings.py
    │   ├── test_settings.py
    │   └── urls.py
    ├── content/
    │   ├── models.py              # Show, Session, Person, ShowPerson
    │   ├── admin.py
    │   ├── views.py               # GET /api/shows/
    │   ├── migrations/
    │   └── tests.py
    └── analytics/
        ├── models.py              # TelegramUser, Event
        ├── services.py            # проверка Telegram initData
        ├── views.py               # POST /api/events/ и отчёты
        └── tests.py
```

## Быстрый запуск в Docker

### 1. Подготовьте конфигурацию

Linux / macOS / Git Bash:

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Откройте `.env` и задайте собственные значения. Для локального запуска каталога
`BOT_TOKEN` можно оставить пустым; для приёма аналитики он обязателен.

### 2. Запустите контейнеры

```bash
docker compose up --build -d
```

При старте автоматически выполняются:

```text
python manage.py migrate --noinput
python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:8000
```

### 3. Создайте администратора

```bash
docker compose exec backend python manage.py createsuperuser
```

Команда интерактивно запросит имя и пароль. Не записывайте реальные учётные
данные в README, `.env.example` или Git.

### 4. Откройте сервисы

- админпанель: `http://localhost:8000/admin/`;
- каталог API: `http://localhost:8000/api/shows/`;
- аналитика: `http://localhost:8000/analytics/` — требуется вход с правами staff.

## Настройки `.env`

| Переменная | Назначение |
|---|---|
| `SECRET_KEY` | Секретный ключ Django |
| `DEBUG` | `True` только для разработки; для production — `False` |
| `POSTGRES_DB` | Имя базы данных |
| `POSTGRES_USER` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | Пароль PostgreSQL |
| `POSTGRES_HOST` | В Docker Compose устанавливается как `db` |
| `POSTGRES_PORT` | Обычно `5432` |
| `ALLOWED_HOSTS` | Хосты через запятую, без схемы и пути |
| `CSRF_TRUSTED_ORIGINS` | Полные origin с `http://` или `https://` |
| `CORS_ALLOWED_ORIGINS` | Origin Mini App и локальных серверов фронта |
| `BOT_TOKEN` | Токен Telegram-бота для проверки `initData` |

Пример сетевых настроек:

```dotenv
ALLOWED_HOSTS=localhost,127.0.0.1,api.example.com
CSRF_TRUSTED_ORIGINS=http://localhost:8000,https://api.example.com
CORS_ALLOWED_ORIGINS=https://username.github.io,http://localhost:8080
```

Origin не содержит путь: для сайта `https://username.github.io/MyApp/` в CORS
указывается только `https://username.github.io`.

`.env` включён в `.gitignore`. Не коммитьте токены, пароли и реальный
`SECRET_KEY`.

## Работа администратора

### Персонал

1. Откройте раздел **«Персонал»**.
2. Создайте персону с ФИО и при необходимости загрузите фотографию.
3. Фото JPG/PNG/WebP конвертируется в WebP; ширина ограничивается 800 px.
4. Пропорции фотографии персоны не ограничиваются.

### Спектакль

1. Откройте **«Спектакли» → «Добавить»**.
2. Заполните название, сцену, отображаемое название сцены, возрастное ограничение,
   анонс и описание.
3. ID создаётся автоматически транслитерацией названия. Например,
   «Анна Каренина» → `anna-karenina`; при совпадении добавляется `-2`, `-3`.
4. Поле **«Подпись в карточке»** необязательно. Пустое значение скрывает плашку.
5. Загрузите постер 16:9. Допустимы JPG, PNG и WebP; результат сохраняется
   как WebP шириной до 1600 px.
6. В инлайне **«Персонал»** выберите существующую персону и роль:
   актёр, постановщик или автор. Поле порядка управляет очерёдностью.
7. Добавьте сеансы в соседнем инлайне.
8. Включите **«Опубликован»** только после загрузки постера и проверки данных.

Поля «особенность спектакля», «рейтинг», «длительность» и «возрастная группа»
из проекта удалены. Возрастное ограничение `age_rating` осталось.

### Сеансы

- ID формируется как `<show_id>-<день><месяц>`, например `anna-karenina-1912`.
- При совпадении добавляется суффикс `-2`, `-3`.
- ID остаётся прежним при редактировании даты, чтобы не ломать аналитику.
- Цена необязательна, но не может быть отрицательной; поддерживаются значения
  `1500.00` и `1500.50`.
- Ссылка должна использовать HTTPS и вести на `bilet.mos.ru` или
  `tickets-external.mos.ru`.
- `available` — билеты доступны;
- `sold_out` — сеанс отображается как распроданный;
- `canceled` — сеанс исключается из публичного API.

Публикация меняет API без передеплоя Mini App. Каталог кэшируется на 60 секунд,
поэтому изменения могут появиться с задержкой до минуты.

## API

### `GET /api/shows/`

Возвращает опубликованные спектакли:

```json
{
  "shows": [
    {
      "id": "anna-karenina",
      "title": "Анна Каренина",
      "author": "Лев Толстой",
      "director": "Имя постановщика",
      "stage": "main",
      "stageLabel": "Основная сцена",
      "ageRating": "16+",
      "isPremiere": true,
      "pushkinCard": true,
      "badgeText": "Премьера сезона",
      "shortHook": "Короткий анонс",
      "description": "Полное описание",
      "image": "https://api.example.com/media/posters/poster.webp",
      "actors": [
        { "name": "Имя актёра", "photo": null }
      ],
      "sessions": [
        {
          "id": "anna-karenina-1912",
          "month": "dec",
          "year": 2026,
          "dateLabel": "19 дек, сб",
          "time": "19:00",
          "status": "available",
          "price": 1500.5,
          "ticketUrl": "https://bilet.mos.ru/event/123/"
        }
      ]
    }
  ]
}
```

Правила:

- неопубликованные спектакли не возвращаются;
- прошедшие и отменённые сеансы не возвращаются;
- сеансы сортируются по дате, спектакли — по названию;
- даты форматируются в часовом поясе Europe/Moscow;
- URL изображений абсолютные;
- `price: null`, если цена не указана;
- `actors[].photo: null`, если фотографии нет;
- `Cache-Control: max-age=60`;
- анонимный лимит каталога — 120 запросов в минуту.

Пустой корректный результат:

```json
{"shows":[]}
```

### `POST /api/events/`

Принимает события `open_app`, `view_show`, `click_buy`. Подпись Telegram
`initData` проверяется через HMAC-SHA256. Некорректная подпись отклоняется,
событие не сохраняется.

Для работы эндпоинта задайте `BOT_TOKEN` в `.env` и пересоздайте backend:

```bash
docker compose up -d --force-recreate backend
```

Токен не передаётся в Mini App и не добавляется в JavaScript.

### `GET /analytics/`

Отчёты доступны только пользователям со статусом staff. Поддерживаются периоды
день, неделя и месяц: пользователи, воронка и топ спектаклей.

## HTTPS для локальной разработки

Для временного внешнего доступа можно использовать Cloudflare Quick Tunnel:

```bash
cloudflared tunnel --url http://localhost:8000 --no-autoupdate
```

После получения `https://<random>.trycloudflare.com`:

1. Добавьте `<random>.trycloudflare.com` в `ALLOWED_HOSTS`.
2. Добавьте полный HTTPS-адрес в `CSRF_TRUSTED_ORIGINS`.
3. В `CORS_ALLOWED_ORIGINS` укажите origin Mini App, а не адрес API.
4. Пересоздайте backend:

   ```bash
   docker compose up -d --force-recreate backend
   ```

5. Обновите `DATA_URL` и `ANALYTICS_URL` в `miniapp/js/config.js`.

Quick Tunnel временный и выдаёт новый адрес после перезапуска. Для production
используйте постоянный домен, HTTPS и обратный прокси.

## Тесты и проверки

Для тестов используется `config.test_settings`: временная SQLite в памяти и
временные каталоги media/static. Запущенный PostgreSQL и реальный `.env` не нужны.

Установите зависимости в виртуальное окружение Python 3.12, затем из каталога
`backend/` выполните:

```bash
python -m pip install -r requirements.txt
python manage.py test content analytics --settings=config.test_settings
python manage.py check --settings=config.test_settings
python manage.py makemigrations --check --dry-run --settings=config.test_settings
```

Ожидаемый результат: 47 тестов проходят, системных ошибок нет, новых миграций
не требуется.

Перед проверкой в Docker можно прогнать тесты внутри контейнера:

```bash
docker compose exec backend python manage.py test content analytics --settings=config.test_settings
```

## Полезные команды Docker

Просмотр состояния:

```bash
docker compose ps
```

Логи backend:

```bash
docker compose logs -f backend
```

Остановка без удаления данных:

```bash
docker compose down
```

PostgreSQL и загруженные изображения хранятся в volumes `postgres_data` и
`media_data`. Не используйте `docker compose down -v` при обычной остановке:
флаг `-v` удаляет данные.

## Перед production-запуском

- установите `DEBUG=False`;
- замените `SECRET_KEY` и пароль БД на стойкие уникальные значения;
- используйте постоянный HTTPS-домен;
- ограничьте `ALLOWED_HOSTS`, CSRF и CORS реальными доменами;
- настройте резервное копирование PostgreSQL и media;
- не публикуйте `.env`, учётные данные администратора и токен бота;
- рассмотрите раздачу media через Nginx или объектное хранилище вместо
  встроенного Django file serving;
- проверьте диплинки и аналитику на реальном Telegram-клиенте.
