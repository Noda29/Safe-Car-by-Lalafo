"""
Обучение и оценка модели риска.
Оценка: leave-scheme-out (GroupKFold по схеме) — обучаемся на одной схеме мошенничества,
проверяем на другой, которую модель не видела. Для сравнения — обычный StratifiedKFold.
Модели: правила (baseline), LogReg на признаках, LogReg на признаках + TF-IDF.

Запуск:  python make_synthetic.py && python train_risk.py
"""
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline

import risk

SEED = 42


def make_lr():
    return Pipeline([("features", risk.FeatureBuilder()),
                     ("lr", LogisticRegression(max_iter=2000, random_state=SEED))])


def make_lr_tfidf():
    feats = ColumnTransformer([
        ("hand", risk.FeatureBuilder(), ["description", "price_usd", "make", "model", "year", "photoDuplicate"]),
        ("tfidf", TfidfVectorizer(preprocessor=risk.clean_text, ngram_range=(1, 2), min_df=3), "description"),
    ])
    return Pipeline([("features", feats), ("lr", LogisticRegression(max_iter=2000, random_state=SEED))])


class Rules:
    """Обёртка, чтобы правила оценивались тем же циклом, что и модели."""
    def fit(self, X, y):
        self.fb = risk.FeatureBuilder().fit(X, y)
        return self

    def predict_proba(self, X):
        s = risk.rules_score(self.fb.transform(X)) / 100
        return np.c_[1 - s, s]


class Blend:
    """Среднее LogReg и правил: модель точнее на известных схемах, правила — на новых."""
    def fit(self, X, y):
        self.lr, self.rules = make_lr().fit(X, y), Rules().fit(X, y)
        return self

    def predict_proba(self, X):
        return (self.lr.predict_proba(X) + self.rules.predict_proba(X)) / 2


MODELS = {"rules": Rules, "logreg": make_lr, "logreg+tfidf": make_lr_tfidf, "blend": Blend}


def recall_at_precision(y, s, p_min=0.9):
    p, r, _ = precision_recall_curve(y, s)
    ok = r[p >= p_min]
    return float(ok.max()) if len(ok) else 0.0


def evaluate(X, y, splits, name):
    print(f"\n=== {name} ===")
    print(f"{'model':14} {'PR-AUC':>7} {'R@P90':>6} {'FPR@65':>7} {'FPR@35':>7} {'recall@65':>9}")
    res = {}
    for mname, factory in MODELS.items():
        oof = np.zeros(len(y))
        for tr, te in splits:
            m = factory().fit(X.iloc[tr], y[tr])
            oof[te] = m.predict_proba(X.iloc[te])[:, 1]
        score = np.round(oof * 100)
        r = {"pr_auc": average_precision_score(y, oof),
             "r_at_p90": recall_at_precision(y, oof),
             "fpr_65": float((score[y == 0] >= 65).mean()),
             "fpr_35": float((score[y == 0] >= 35).mean()),
             "recall_65": float((score[y == 1] >= 65).mean())}
        res[mname] = r
        print(f"{mname:14} {r['pr_auc']:7.3f} {r['r_at_p90']:6.2f} {r['fpr_65']:7.1%} {r['fpr_35']:7.1%} {r['recall_65']:9.1%}")
    return res


def main():
    df = pd.read_csv(risk.HERE / "data" / "synthetic_listings.csv")
    X = risk.to_frame(df.to_dict("records"))
    y = df["label"].to_numpy()
    print(f"{len(df)} объявлений, доля мошеннических {y.mean():.0%} (baseline PR-AUC = {y.mean():.2f})")

    # leave-scheme-out: нормальные объявления случайно раскладываем по группам схем,
    # чтобы в каждом тестовом фолде были и мошеннические (одной схемы), и нормальные
    rng = np.random.default_rng(SEED)
    schemes = sorted(df.loc[df.label == 1, "scheme"].unique())
    groups = np.where(df.label == 1, df.scheme, rng.choice(schemes, len(df)))
    lso = list(GroupKFold(n_splits=len(schemes)).split(X, y, groups))
    for tr, te in lso:
        print("  fold: train на", sorted(set(df.scheme.iloc[tr]) - {"normal"}),
              "-> test на", sorted(set(df.scheme.iloc[te]) - {"normal"}))
    r_lso = evaluate(X, y, lso, "leave-scheme-out (главная метрика)")
    r_kf = evaluate(X, y, list(StratifiedKFold(5, shuffle=True, random_state=SEED).split(X, y)),
                    "StratifiedKFold 5 (для сравнения)")

    # финальная модель — LogReg на признаках: объясняется через коэффициенты
    final = make_lr().fit(X, y)
    joblib.dump(final, risk.MODEL_PATH)
    risk.PRICE_REF_PATH.write_text(json.dumps(final.named_steps["features"].price_ref_, ensure_ascii=False, indent=1))
    print("\nКоэффициенты LogReg:")
    for f, c in sorted(zip(risk.FEATURES, final.named_steps["lr"].coef_[0]), key=lambda t: -t[1]):
        print(f"  {f:16} {c:+.2f}")
    print(f"  intercept        {final.named_steps['lr'].intercept_[0]:+.2f}")
    (risk.HERE / "data" / "risk_metrics.json").write_text(
        json.dumps({"leave_scheme_out": r_lso, "stratified_5fold": r_kf, "n": len(df)}, indent=1))
    print("saved:", risk.MODEL_PATH.name, risk.PRICE_REF_PATH.name, "data/risk_metrics.json")


if __name__ == "__main__":
    main()
