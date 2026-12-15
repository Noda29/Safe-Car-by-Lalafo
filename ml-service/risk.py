"""
Оценка риска мошенничества для объявления о продаже авто.
- extract_flags(): признаки из текста (регулярки, как в правилах фронта Улука).
- FeatureBuilder: sklearn-трансформер. На fit запоминает медианы цен по (марка, модель, год),
  на transform отдаёт вектор признаков. Медианы считаются ТОЛЬКО на train-фолде -> нет утечки.
- rules_score(): baseline на правилах и фолбэк, если модель не загрузилась.
- assess(): то, что вызывает /ml/assess.
"""
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from make_synthetic import CARS, USD_KGS

HERE = Path(__file__).parent
MODEL_PATH = HERE / "risk_model.joblib"
PRICE_REF_PATH = HERE / "data" / "price_ref.json"

# «без предоплаты», «предоплату не беру» и т.п. вырезаем ДО поиска слова «предоплата»
NEGATED_PREPAY = re.compile(
    r"(?:без|никак[а-я]*|не (?:прошу|беру|нуж[а-я]*|требую))\s+(?:предоплат|задат|аванс)[а-я]*"
    r"|(?:предоплат|задат|аванс)[а-я]*\s+(?:не (?:нуж|треб|бер|прош)[а-я]*|нет)")

PATTERNS = {
    # ловим смысл, а не фразы из синтетики: проверено на 65 реальных объявлениях и форме (тест №3)
    "prepay": r"пред[ -]?оплат|задат(?:ок|к)|аванс|брон(?:ь|ю|и(?!р)(?!\s*пл[её]н))|заброниров|оплата частями"
              r"|\d+ ?% (?:при заказе|сразу|вперед|на сч)",
    "messenger": r"whats\s*app|ва[тц]с?[ао]п|telegram|телеграм|t\.me/|wa\.me/",
    "urgency": r"срочн|только сегодня|прямо сейчас|много желающих|кто первый|успейте",
    "other_city": r"в другом городе|нахожусь в|в командировке|покажет родственник|за границей"
                  r"|у родственник|у брата|у сестры",
    "delivery": r"доставк|пригон|перегон|под заказ|привез[её]м|с аукцион",
    "no_viewing": r"осмотр (?:только )?после|показ (?:только )?после|фото по запросу не",
}
FEATURES = list(PATTERNS) + ["price_below", "photo_duplicate"]

REASONS = {
    "prepay": "В описании упоминается предоплата или задаток.",
    "messenger": "Для связи указан сторонний мессенджер.",
    "urgency": "Срочность может подталкивать к быстрому решению.",
    "other_city": "Продавец пишет, что находится в другом месте и не покажет авто сам.",
    "delivery": "Авто «под заказ» или с доставкой — частый сценарий с крупной предоплатой.",
    "no_viewing": "Осмотр или фото только после оплаты брони.",
    "price_below": "Цена заметно ниже рыночной для этой марки, модели и года.",
    "photo_duplicate": "Это фото уже встречалось в другом объявлении.",
}


def clean_text(text):
    t = (text or "").lower().replace("ё", "е")
    return NEGATED_PREPAY.sub(" ", t)


def extract_flags(text):
    t = clean_text(text)
    return {name: int(bool(re.search(p, t))) for name, p in PATTERNS.items()}


# Как марки и модели пишут в объявлениях (кроме официального названия)
MAKE_ALIASES = {"Toyota": ["тойота"], "Honda": ["хонда"], "Lexus": ["лексус"],
                "Mercedes-Benz": ["mercedes", "мерседес", "мерс"], "Hyundai": ["хендай", "хундай", "хюндай"],
                "Kia": ["киа"], "Subaru": ["субару"], "Volkswagen": ["vw", "фольксваген"],
                "Chevrolet": ["шевроле"]}
MODEL_ALIASES = {"Camry": ["камри"], "Prius": ["приус"], "Land Cruiser": ["ленд крузер", "крузак", "lc ?200", "lc ?300"],
                 "RAV4": ["rav ?4", "рав ?4"], "Corolla": ["королла"], "Fit": ["фит"], "CR-V": ["crv", "срв"],
                 "Accord": ["аккорд"], "E-Class": ["e ?класс", "е ?класс", "w212", "w213"],
                 "S-Class": ["s ?класс", "w222", "w223"], "Sonata": ["соната"], "Tucson": ["туссан", "тусон"],
                 "Sportage": ["спортейдж"], "Outback": ["аутбек", "аутбэк"], "Forester": ["форестер"],
                 "Passat": ["пассат"], "Cobalt": ["кобальт"]}
# год: 1980–2029, но не цена ("$2000", "2000 сом") и не пробег ("2015 км")
YEAR_RE = re.compile(r"(?<![\d$])(19[89]\d|20[0-2]\d)(?!\d)(?!\s*(?:сом|\$|usd|долл|км|тыс))")


def _has(text, word):
    return re.search(r"(?<![a-zа-я0-9])" + word + r"(?![a-zа-я0-9])", text) is not None


def find_car(description, make=None):
    """(марка, модель) из текста, если их не прислали. Нет совпадения -> None."""
    t = (description or "").lower().replace("ё", "е")
    if not make:
        make = next((mk for mk in CARS
                     if _has(t, re.escape(mk.lower())) or any(_has(t, a) for a in MAKE_ALIASES.get(mk, []))), None)
    for mk, models in CARS.items():
        if make and mk != make:
            continue
        for m in models:
            if _has(t, re.escape(m.lower())) or any(_has(t, a) for a in MODEL_ALIASES.get(m, [])):
                return mk, m  # модель однозначно задаёт марку («Camry» -> Toyota)
    return make, None


def find_year(description):
    m = YEAR_RE.search((description or "").lower())
    return int(m.group(1)) if m else None


def to_usd(price, currency):
    if not price or price <= 0:
        return None
    usd = price if (currency or "KGS").upper() == "USD" else price / USD_KGS
    # < $300 — не цена авто, а ошибка ввода или аренда (6000 сом за Sonata 2020): не считаем «ниже рынка»
    return usd if usd >= 300 else None


# рассрочка / выкуп / лизинг: в поле «цена» часто первый взнос, а не цена машины —
# сравнивать её с рынком нельзя (на 2045 живых объявлениях это давало ложные тревоги)
INSTALLMENT = re.compile(r"первоначальн[а-я]* взнос|перв[а-я]* взнос|рассрочк|под выкуп|последующим выкупом|лизинг")


def to_frame(items):
    """Список словарей как во входе API -> DataFrame для модели."""
    rows = []
    for it in items:
        # марка/модель/год из входа; чего нет — достаём из текста (во фронте нет этих полей)
        desc = it.get("description")
        make, model = it.get("make"), it.get("model")
        if not model:
            make, model = find_car(desc, make)
        year = it.get("year") or find_year(desc)
        rows.append({"description": desc or "",
                     "price_usd": None if INSTALLMENT.search((desc or "").lower())
                     else to_usd(it.get("price"), it.get("currency")),
                     "make": make, "model": model, "year": year,
                     "photoDuplicate": int(bool(it.get("photoDuplicate")))})
    return pd.DataFrame(rows)


# ---------- цены ----------
def build_price_ref(df, y=None):
    """Рыночная цена по году для каждой 'марка|модель': log(цена) = a + b*год (прямая по точкам).
    Берём только нормальные объявления (y == 0): мошеннические с заниженной ценой тянули бы рынок вниз.
    Прямая по всем годам устойчивее, чем медиана по 3–8 объявлениям одного года."""
    d = df if y is None else df[np.asarray(y) == 0]
    d = d.dropna(subset=["price_usd", "make", "model", "year"])
    ref = {}
    for (mk, md), g in d.groupby(["make", "model"]):
        if len(g) >= 10 and g["year"].nunique() >= 3:
            b, a = np.polyfit(g["year"].astype(float), np.log(g["price_usd"].astype(float)), 1)
            # годы, на которых строили прямую: за их пределами не экстраполируем
            ref[f"{mk}|{md}"] = [float(a), float(b), int(g["year"].min()), int(g["year"].max())]
    return ref


def lookup_ref(ref, make, model, year):
    """Ожидаемая рыночная цена (USD) или None, если модель неизвестна."""
    if not (make and model and year) or (isinstance(year, float) and math.isnan(year)):
        return None
    ab = ref.get(f"{make}|{model}")
    if not ab:
        return None
    year = int(year)
    if len(ab) == 4 and not (ab[2] - 1 <= year <= ab[3] + 1):
        return None  # год вне данных (напр. 1994 при данных 2008–2024) — цену не сравниваем
    return float(math.exp(ab[0] + ab[1] * year))


def price_below(ref, row):
    """На сколько цена ниже медианы: 0.4 = на 40% ниже. Нет данных -> 0."""
    r = lookup_ref(ref, row["make"], row["model"], row["year"])
    p = row["price_usd"]
    if not r or p is None or (isinstance(p, float) and math.isnan(p)):
        return 0.0
    return float(min(max(1 - p / r, 0.0), 1.0))


class FeatureBuilder(BaseEstimator, TransformerMixin):
    def fit(self, X, y=None):
        self.price_ref_ = build_price_ref(X, y)
        return self

    def transform(self, X):
        out = []
        for _, row in X.iterrows():
            f = extract_flags(row["description"])
            f["price_below"] = price_below(self.price_ref_, row)
            f["photo_duplicate"] = int(row["photoDuplicate"])
            out.append([f[k] for k in FEATURES])
        return np.array(out, dtype=float)


# ---------- правила (baseline + фолбэк) ----------
RULE_POINTS = {"prepay": 40, "messenger": 15, "urgency": 10, "other_city": 15,
               "delivery": 10, "no_viewing": 20, "photo_duplicate": 35}


def rules_one(f):
    """f — словарь признаков. Возвращает (score 0–100, список причин)."""
    score, reasons = 0, []
    for k, pts in RULE_POINTS.items():
        if f[k]:
            score += pts
            reasons.append(REASONS[k])
    if f["price_below"] >= 0.25:
        score += 30
        reasons.append(REASONS["price_below"])
    elif f["price_below"] >= 0.15:
        score += 15
        reasons.append(REASONS["price_below"])
    return min(score, 100), reasons


def rules_score(feature_matrix):
    return np.array([rules_one(dict(zip(FEATURES, r)))[0] for r in feature_matrix])


# ---------- сервис ----------
_model = None
_price_ref = {}


def load():
    """Грузим модель при старте. Если файла нет — работаем на правилах."""
    global _model, _price_ref
    import joblib
    if PRICE_REF_PATH.exists():
        _price_ref = json.loads(PRICE_REF_PATH.read_text(encoding="utf-8"))
    try:
        _model = joblib.load(MODEL_PATH)
    except Exception as e:
        print("risk model not loaded, using rules:", e)
        _model = None
    return _model is not None


def status():
    return "loaded" if _model is not None else "rules_only"


def level(score):
    return "low" if score < 35 else "medium" if score < 65 else "high"


def assess(item):
    X = to_frame([item])
    if _model is not None:
        # blend: среднее LogReg и правил (на новых схемах правила обобщают лучше, см. train_risk.py)
        x = _model.named_steps["features"].transform(X)[0]
        p_model = 100 * _model.predict_proba(X)[0, 1]
        s_rules, reasons = rules_one(dict(zip(FEATURES, x)))
        score = int(round((p_model + s_rules) / 2))
        contrib = dict(zip(FEATURES, _model.named_steps["lr"].coef_[0] * x))  # вклад в логит
        rev = {v: k for k, v in REASONS.items()}
        reasons.sort(key=lambda r: -contrib[rev[r]])  # самые весомые причины — первыми
        source = "model"
    else:
        f = FeatureBuilder()
        f.price_ref_ = _price_ref
        x = f.transform(X)[0]
        score, reasons = rules_one(dict(zip(FEATURES, x)))
        source = "rules"
    if not reasons:
        reasons = ["Явных признаков риска не найдено."]
    return {"score": score, "level": level(score), "reasons": reasons, "source": source}
