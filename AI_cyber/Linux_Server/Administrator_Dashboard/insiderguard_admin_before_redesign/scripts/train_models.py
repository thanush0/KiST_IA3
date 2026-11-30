"""Train/evaluate SVM, Decision Tree, Random Forest, KNN on a LABELLED CSV you supply and store real metrics.
CSV columns: backend.detection.FEATURES + `label` (0 = normal, 1 = insider-threat-like).
Usage: python scripts/train_models.py --csv data.csv [--activate-best]"""
import argparse, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import joblib, numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix, classification_report
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from backend.detection import FEATURES
from config import get_settings
from database.connection import init_db, SessionLocal
from database.models import ModelMetric, utcnow

MODELS = {"Support Vector Machine": lambda: make_pipeline(StandardScaler(), SVC(probability=True, random_state=42)),
          "Decision Tree": lambda: make_pipeline(StandardScaler(), DecisionTreeClassifier(random_state=42)),
          "Random Forest": lambda: make_pipeline(StandardScaler(), RandomForestClassifier(n_estimators=200, random_state=42)),
          "K-Nearest Neighbors": lambda: make_pipeline(StandardScaler(), KNeighborsClassifier())}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--csv", required=True); ap.add_argument("--version", default=None)
    ap.add_argument("--activate-best", action="store_true"); a = ap.parse_args()
    df = pd.read_csv(a.csv)
    missing = [c for c in FEATURES + ["label"] if c not in df.columns]
    if missing: sys.exit(f"CSV missing columns: {missing}")
    X, y = df[FEATURES], df["label"].astype(int)
    if y.nunique() < 2 or y.value_counts().min() < 10: sys.exit("Need both classes with at least 10 samples each")
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
    version = a.version or utcnow().strftime("%Y%m%d%H%M")
    rng = np.random.default_rng(42); results = []
    for name, mk in MODELS.items():
        m = mk(); t0 = time.perf_counter(); m.fit(Xtr, ytr); train_t = time.perf_counter() - t0
        t0 = time.perf_counter(); pred = m.predict(Xte); inf_ms = (time.perf_counter() - t0) / len(Xte) * 1000
        cv = cross_val_score(mk(), Xtr, ytr, cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring="f1")
        noisy = Xte + rng.normal(0, 0.1, Xte.shape) * Xte.std().values  # robustness: 10% Gaussian feature noise
        f1n = f1_score(yte, m.predict(noisy), zero_division=0); f1c = f1_score(yte, pred, zero_division=0)
        est = m[-1]; fi = dict(zip(FEATURES, map(float, est.feature_importances_))) if hasattr(est, "feature_importances_") else None
        results.append((name, m, ModelMetric(
            model_name=name, version=version, trained_at=utcnow(), dataset_size=len(df), accuracy=accuracy_score(yte, pred),
            precision=precision_score(yte, pred, zero_division=0), recall=recall_score(yte, pred, zero_division=0), f1=f1c,
            confusion_matrix=confusion_matrix(yte, pred, labels=[0, 1]).tolist(),
            classification_report=classification_report(yte, pred, output_dict=True, zero_division=0),
            cv_scores={"metric": "f1", "folds": cv.tolist(), "mean": float(cv.mean()), "std": float(cv.std())},
            train_time_s=train_t, inference_time_ms=inf_ms, feature_importance=fi,
            class_distribution={"normal": int((y == 0).sum()), "threat": int((y == 1).sum())},
            robustness={"test": "10% Gaussian noise on test features", "f1_clean": f1c, "f1_noisy": f1n, "f1_drop": f1c - f1n},
            limitations="Evaluated on a single stratified 80/20 split plus 5-fold CV of the supplied dataset only; no external or live validation. Scores are uncalibrated.")))
    init_db()
    # select on cross-validation of the TRAINING split only; picking by hold-out F1 would make the reported hold-out score optimistic
    best = max(results, key=lambda r: r[2].cv_scores["mean"])
    with SessionLocal() as db:
        if a.activate_best: db.query(ModelMetric).update({ModelMetric.is_active: False})
        for name, m, row in results:
            row.is_active = bool(a.activate_best and name == best[0]); db.add(row)
        db.commit()
    if a.activate_best:
        os.makedirs(os.path.dirname(get_settings().model_path), exist_ok=True)
        joblib.dump(best[1], get_settings().model_path); print(f"Activated {best[0]} -> {get_settings().model_path}")
    for n, _, r in results: print(f"{n:24s} acc={r.accuracy:.3f} prec={r.precision:.3f} rec={r.recall:.3f} f1={r.f1:.3f}")


if __name__ == "__main__":
    main()
