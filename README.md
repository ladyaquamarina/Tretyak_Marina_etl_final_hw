# Третьяк Марина Денисовна итоговое дз модуль 4
## Работа с Yandex DataTransfer

---

## Структура репозитория

```
etl_final_hw/
├── yql/
│   ├── 01_create_table.yql       # DDL: создание таблицы transactions_v2
│   ├── 02_insert_sample.yql      # DML: вставка 10 тестовых строк
│   ├── 03_verify_data.yql        # COUNT(*) — общее кол-во строк
│   ├── 04_verify_sample_rows.yql # SELECT первых 20 строк
│   └── 05_verify_stats.yql       # Статистика по call_status
├── scripts/
│   └── generate_data.py          # Генерация ~32 МБ данных + загрузка в YDB
├── transactions_v2.csv           # Сгенерированный датасет (320 032 строки, 32 МБ)
└── README.md
```

---

## Шаг 1. Создать YDB базу данных

1. Перейти в [Yandex Cloud Console](https://console.yandex.cloud) -> **Managed Service for YDB**
2. Нажать **Создать базу данных**
3. Режим: **Бессерверный (Serverless)**
4. Имя: `etl-hw-db`

---

## Шаг 2. Создать сервисный аккаунт

1. **IAM -> Сервисные аккаунты -> Создать**
2. Имя: `etl-hw-sa`
3. Роли: `storage.editor`, `ydb.editor`
4. Создать и скачать **JSON-ключ**

---

## Шаг 3. Создать бакет Object Storage

1. Перейти в **Object Storage -> Создать бакет**
2. Имя: `etl-hw-bucket`
3. Доступ: **Приватный**

---

## Шаг 4. Создать таблицу в YDB

Открыть YDB -> выбрать базу -> вкладка **SQL-запросы** -> вставить и выполнить yql/01_create_table.yql

---

## Шаг 5. Загрузить данные в YDB

```bash
# Установить ydb CLI
curl -sSL https://storage.yandexcloud.net/yandexcloud-ydb/install.sh | bash

# Импортировать CSV
ydb -e grpcs://ydb.serverless.yandexcloud.net:2135 \
    -d /ru-central1/<folder_id>/<db_id> \
    --sa-key-file sa-key.json \
    import file csv \
    --path transactions_v2 \
    --input-file transactions_v2.csv \
    --header
```

CSV уже готов: `transactions_v2.csv` — **320 032 строки, 32 МБ**

### Проверить вставку yql/03_verify_data.yql

Ожидаемый результат: 320 032

---

## Шаг 6. Создать трансфер Data Transfer

### 6.1 Эндпоинт-источник (YDB)

1. **Data Transfer -> Эндпоинты -> Создать**
2. Тип: **YDB (источник)**
3. База данных: выбрать `etl-hw-db`
4. Сервисный аккаунт: `etl-hw-sa`

### 6.2 Эндпоинт-приёмник (Object Storage)

1. **Data Transfer -> Эндпоинты -> Создать**
2. Тип: **Object Storage (приёмник)**
3. Бакет: `etl-hw-bucket`
4. Сервисный аккаунт: `etl-hw-sa`
5. Выходной формат: **CSV**
6. Сжатие: **UNCOMPRESSED**
7. Имя папки: `from_YDB`

### 6.3 Трансфер

1. **Data Transfer -> Трансферы _> Создать**
2. Тип: **Копирование (Snapshot)**
3. Источник: выбрать созданный YDB-эндпоинт
4. Приёмник: выбрать Object Storage-эндпоинт
5. **Активировать** трансфер
6. Дождаться статуса **Завершён**

---

## Шаг 7. Проверить результат

1. Перейти в **Object Storage -> `etl-hw-bucket`**
2. Открыть папку `from_YDB`
3. Убедиться, что присутствует файл `transactions_v2.csv` с данными

---

## YQL-скрипты (краткая сводка)

| Файл | Назначение |
|------|-----------|
| `yql/01_create_table.yql` | Создание таблицы `transactions_v2` |
| `yql/02_insert_sample.yql` | Вставка 10 тестовых строк |
| `yql/03_verify_data.yql` | `COUNT(*)` — проверка кол-ва строк |
| `yql/04_verify_sample_rows.yql` | `SELECT … LIMIT 20` — просмотр данных |
| `yql/05_verify_stats.yql` | Статистика по `call_status` |
