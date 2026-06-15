"""
generate_data.py
================
Генерирует CSV-файл transactions_v2.csv объёмом ~30 МБ
и вставляет данные в YDB таблицу `transactions_v2` через YDB Python SDK.

Требования:
    pip install ydb

Использование:
    # Только сгенерировать CSV
    python generate_data.py --csv-only

    # Сгенерировать CSV + загрузить в YDB
    python generate_data.py \
        --endpoint grpcs://ydb.serverless.yandexcloud.net:2135 \
        --database /ru-central1/<folder_id>/<db_id> \
        --sa-key-file /path/to/sa-key.json
"""

import argparse
import csv
import os
import random
import sys
from datetime import datetime, timedelta

TARGET_SIZE_MB = 32  # целевой размер чуть больше 30 МБ

CAMPAIGN_TYPES = [
    "credit_card_offer", "loan_offer", "insurance",
    "mortgage_offer", "deposit_offer", "investment_offer",
]
CALL_STATUSES = ["answered", "no_answer", "busy", "voicemail", "dropped"]
CLIENT_RESPONSES = [
    "interested", "not_interested", "callback",
    "no_response", "already_customer", "do_not_call",
]
REGION_CODES = [
    "DE-HE", "DE-BY", "DE-BE", "FR-75", "FR-13", "FR-69",
    "PL-MZ", "PL-DS", "PL-PK", "ES-MD", "ES-CT", "ES-AN",
    "IT-LO", "IT-RM", "IT-NA", "AT-W",  "CH-ZH", "NL-NH",
    "BE-BRU", "CZ-PR", "HU-BP", "SK-BA", "RO-B",  "BG-SO",
]


def random_call_time(start: datetime, days: int = 60) -> str:
    delta = timedelta(
        days=random.randint(0, days - 1),
        hours=random.randint(8, 19),
        minutes=random.randint(0, 59),
        seconds=random.randint(0, 59),
    )
    return (start + delta).strftime("%Y-%m-%d %H:%M:%S")


def generate_row(idx: int, base_date: datetime) -> dict:
    status = random.choice(CALL_STATUSES)
    duration = 0
    if status == "answered":
        duration = random.randint(30, 600)
    follow_up = random.random() < 0.35 and status == "answered"
    return {
        "call_id": f"call_{base_date.strftime('%Y%m%d')}_{idx:07d}",
        "call_time": random_call_time(base_date),
        "client_id": f"client_{random.randint(1000, 99999)}",
        "region_code": random.choice(REGION_CODES),
        "campaign_type": random.choice(CAMPAIGN_TYPES),
        "call_status": status,
        "client_response": random.choice(CLIENT_RESPONSES) if status == "answered" else "no_response",
        "duration_sec": duration,
        "follow_up_required": str(follow_up).lower(),
    }


def generate_csv(output_path: str) -> int:
    base_date = datetime(2026, 5, 1)
    target_bytes = TARGET_SIZE_MB * 1024 * 1024
    fieldnames = [
        "call_id", "call_time", "client_id", "region_code",
        "campaign_type", "call_status", "client_response",
        "duration_sec", "follow_up_required",
    ]

    print(f"Генерация данных → {output_path}")
    count = 0
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        while f.tell() < target_bytes:
            count += 1
            writer.writerow(generate_row(count, base_date))
            if count % 50_000 == 0:
                size_mb = f.tell() / 1024 / 1024
                print(f"  {count:,} строк, {size_mb:.1f} МБ ...")

    size_mb = os.path.getsize(output_path) / 1024 / 1024
    print(f"Готово: {count:,} строк, {size_mb:.1f} МБ → {output_path}")
    return count


def insert_into_ydb(csv_path: str, endpoint: str, database: str, sa_key_file: str):
    try:
        import ydb
        import ydb.iam
    except ImportError:
        print("Установите SDK: pip install ydb")
        sys.exit(1)

    credentials = ydb.iam.ServiceAccountCredentials.from_file(sa_key_file)
    driver_config = ydb.DriverConfig(endpoint, database, credentials=credentials)

    BATCH_SIZE = 1000
    fieldnames = [
        "call_id", "call_time", "client_id", "region_code",
        "campaign_type", "call_status", "client_response",
        "duration_sec", "follow_up_required",
    ]

    upsert_yql = """
DECLARE $rows AS List<Struct<
    call_id: Utf8,
    call_time: Utf8,
    client_id: Utf8,
    region_code: Utf8,
    campaign_type: Utf8,
    call_status: Utf8,
    client_response: Utf8,
    duration_sec: Int32,
    follow_up_required: Bool
>>;

REPLACE INTO `transactions_v2`
SELECT * FROM AS_TABLE($rows);
"""

    def make_params(batch):
        return {
            "$rows": [
                {
                    "call_id": r["call_id"],
                    "call_time": r["call_time"],
                    "client_id": r["client_id"],
                    "region_code": r["region_code"],
                    "campaign_type": r["campaign_type"],
                    "call_status": r["call_status"],
                    "client_response": r["client_response"],
                    "duration_sec": int(r["duration_sec"]),
                    "follow_up_required": r["follow_up_required"].lower() == "true",
                }
                for r in batch
            ]
        }

    with ydb.Driver(driver_config) as driver:
        driver.wait(fail_fast=True, timeout=10)
        pool = ydb.SessionPool(driver)

        total = 0
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            for row in reader:
                batch.append(row)
                if len(batch) >= BATCH_SIZE:
                    params = make_params(batch)
                    pool.retry_operation_sync(
                        lambda s, p=params: s.transaction().execute(
                            upsert_yql, p, commit_tx=True
                        )
                    )
                    total += len(batch)
                    batch = []
                    if total % 50_000 == 0:
                        print(f"  Вставлено {total:,} строк ...")
            if batch:
                params = make_params(batch)
                pool.retry_operation_sync(
                    lambda s, p=params: s.transaction().execute(
                        upsert_yql, p, commit_tx=True
                    )
                )
                total += len(batch)

    print(f"Загрузка завершена: {total:,} строк вставлено в YDB.")


def main():
    parser = argparse.ArgumentParser(description="Генерация и загрузка данных в YDB")
    parser.add_argument("--csv-only", action="store_true",
                        help="Только сгенерировать CSV, не загружать в YDB")
    parser.add_argument("--output", default="transactions_v2.csv",
                        help="Путь к выходному CSV-файлу (по умолчанию: transactions_v2.csv)")
    parser.add_argument("--endpoint", help="YDB endpoint (grpcs://...)")
    parser.add_argument("--database", help="YDB database path (/ru-central1/...)")
    parser.add_argument("--sa-key-file", help="Путь к JSON-ключу сервисного аккаунта")
    args = parser.parse_args()

    generate_csv(args.output)

    if not args.csv_only:
        if not all([args.endpoint, args.database, args.sa_key_file]):
            print("\nДля загрузки в YDB укажите --endpoint, --database, --sa-key-file")
            print("Или используйте --csv-only для только генерации файла.")
            sys.exit(1)
        insert_into_ydb(args.output, args.endpoint, args.database, args.sa_key_file)


if __name__ == "__main__":
    main()
