"""
Генерация синтетических объявлений о продаже авто.
Нормальные и мошеннические идут через ОДНУ функцию make_listing() с одними и теми же
пулами фраз — отличаются только вероятности признаков и скидка (из data/schemes.json).
Иначе модель выучит «стиль генератора», а не признаки мошенничества.

Запуск:  python make_synthetic.py            -> data/synthetic_listings.csv
"""
import csv
import json
import math
import random
from pathlib import Path

HERE = Path(__file__).parent
USD_KGS = 87.5  # фиксированный курс для демо

# марка -> {модель: цена нового-ish авто 2024 г. в USD} (порядок цен, не точные данные)
CARS = {
    "Toyota": {"Camry": 28000, "Prius": 22000, "Land Cruiser": 75000, "RAV4": 30000, "Corolla": 20000},
    "Honda": {"Fit": 12000, "CR-V": 27000, "Accord": 25000},
    "Lexus": {"RX": 50000, "GX": 60000},
    "Mercedes-Benz": {"E-Class": 45000, "S-Class": 90000},
    "Hyundai": {"Sonata": 21000, "Tucson": 24000},
    "Kia": {"K5": 20000, "Sportage": 23000},
    "Subaru": {"Outback": 25000, "Forester": 24000},
    "Volkswagen": {"Passat": 18000},
    "Chevrolet": {"Cobalt": 9000},
}

CONDITION = ["В хорошем состоянии.", "Не бит, не крашен.", "Один хозяин.", "Машина ухоженная.",
             "Вложений не требует.", "Есть мелкие царапины.", "Салон чистый, не курили.",
             "Состояние отличное.", "Двигатель и коробка в порядке."]
EQUIP = ["Кожаный салон.", "Камера заднего вида.", "Подогрев сидений.", "Новая резина.",
         "Люк.", "Климат-контроль.", "Литые диски.", "Полный электропакет."]
DOCS = ["Растаможен.", "На учёте в КР.", "Документы в порядке.", "Учёт КР, техпаспорт на руках."]
CLOSING = ["Торг уместен.", "Звоните.", "Обмен не интересует.", "Возможен обмен.",
           "Без торга.", "Звонить после 10:00.", ""]

SIGNALS = {
    "prepay": ["Для брони нужна предоплата {sum}.", "Задаток обязателен.", "Бронь после аванса.",
               "Предоплата 30%, остальное при получении.", "Переведите задаток на карту, и машина ваша."],
    "no_prepay": ["Без предоплаты, смотрите вживую.", "Предоплату не беру.", "Задаток не нужен."],
    "messenger": ["Пишите в WhatsApp.", "Только WhatsApp.", "Пишите в Telegram.",
                  "Звоните или пишите в WhatsApp."],
    "urgency": ["Срочно!", "Срочная продажа.", "Только сегодня по такой цене.", "Нужно продать срочно."],
    "other_city": ["Я сейчас в другом городе.", "Нахожусь в Москве, машина в Бишкеке у брата.",
                   "Сам в командировке, покажет родственник."],
    "delivery": ["Доставка из Кореи.", "Пригон из Дубая под заказ.", "Привезём из Грузии за 3 недели.",
                 "Под заказ из Кореи, растаможка включена."],
    "no_viewing": ["Осмотр только после брони.", "Показ после предоплаты.", "Фото по запросу не высылаю."],
}


# Реальные цены Lalafo (собраны 15.12.2026, ~1100 объявлений): log(цена) = a + b*год по каждой модели
_LALAFO = HERE / "data" / "lalafo_prices.json"
REAL_FIT = json.loads(_LALAFO.read_text(encoding="utf-8"))["fit"] if _LALAFO.exists() else {}


def market_price_usd(make, model, year, rng):
    """Рыночная цена * шум ±12%. Есть реальные цены Lalafo — берём их, иначе прикидка по таблице CARS."""
    fit = REAL_FIT.get(f"{make}|{model}")
    base = math.exp(fit[0] + fit[1] * year) if fit else CARS[make][model] * 0.94 ** (2024 - year)
    return base * rng.lognormvariate(0, 0.12)


def make_listing(profile, rng):
    """Одна функция для всех классов. profile = блок 'synthetic' из schemes.json."""
    make = rng.choice(list(CARS))
    model = rng.choice(list(CARS[make]))
    year = rng.randint(2008, 2024)
    price_usd = market_price_usd(make, model, year, rng)

    lo, hi = profile["discount"]
    if rng.random() < profile.get("urgent_sale_share", 0):  # честная срочная продажа ниже рынка
        lo, hi = profile["urgent_sale_discount"]
    price_usd *= 1 - rng.uniform(lo, hi)

    currency = rng.choice(["USD", "KGS"])
    price = round(price_usd, -2) if currency == "USD" else round(price_usd * USD_KGS, -4)

    sentences = rng.sample(CONDITION, rng.randint(1, 3)) + rng.sample(EQUIP, rng.randint(0, 2))
    sentences.append(rng.choice(DOCS))
    sentences.append(f"Пробег {rng.randint(40, 320)} тыс. км.")
    p = profile["p"]
    for name, phrases in SIGNALS.items():
        if rng.random() < p[name]:
            text = rng.choice(phrases)
            dep = round(price * rng.uniform(0.1, 0.3), -2 if currency == "USD" else -3)
            text = text.format(sum=f"${dep:,.0f}" if currency == "USD" else f"{dep:,.0f} сом")
            sentences.insert(rng.randint(0, len(sentences)), text.replace(",", " "))
    sentences.append(rng.choice(CLOSING))

    return {
        "description": f"{make} {model} {year}. " + " ".join(s for s in sentences if s),
        "price": int(price), "currency": currency, "make": make, "model": model, "year": year,
        "photoDuplicate": int(rng.random() < p["photo_duplicate"]),
    }


def main(n_normal=1200, n_per_scheme=400, seed=42):
    rng = random.Random(seed)
    cfg = json.loads((HERE / "data" / "schemes.json").read_text(encoding="utf-8"))
    rows = []
    for _ in range(n_normal):
        rows.append({**make_listing(cfg["normal"]["synthetic"], rng), "label": 0, "scheme": "normal"})
    for s in cfg["schemes"]:
        for _ in range(n_per_scheme):
            rows.append({**make_listing(s["synthetic"], rng), "label": 1, "scheme": s["id"]})
    rng.shuffle(rows)
    for i, r in enumerate(rows):
        r["id"] = f"syn-{i:05d}"

    out = HERE / "data" / "synthetic_listings.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "description", "price", "currency", "make", "model",
                                          "year", "photoDuplicate", "label", "scheme"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} объявлений -> {out}")


if __name__ == "__main__":
    main()
