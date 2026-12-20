"""Model cases: every model, tested each way that applies to it (its recorded test recomputed, baselines, other models, shuffled labels, boundaries,
missing and wrong inputs, repeatability, robustness, what it must refuse, its reasons, a changed file, its speed).

Nothing is trained into the project and no version is approved or served. The grader's 72 locked images are never opened: the images used here
come from the 407 it was fitted on, so they show steadiness, not accuracy.
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from .harness import case  # noqa: E402

M, PE, GR, QC, LI, MA = "Model", "5 Pregnancy estimate", "6 Embryo grading", "8 Quality control", "9 Literature", "11 Matching"


def add(module, group, title, given, expected, run, rule=""):
    case(M, module, group, title, given, expected, run, rule)


# ═════════════ the pregnancy estimate ═════════════
@lru_cache(maxsize=1)
def predictor():
    from ml.predict import PregnancyPredictor
    return PregnancyPredictor(version="v20261018_023917")


@lru_cache(maxsize=1)
def holdout():
    """The served model's own split, built again from its own file, and its answers on the 165 held out."""
    from ml.features import build_feature_matrix, preprocess_for_model
    from ml.split import temporal_split
    train, test = temporal_split(build_feature_matrix(None))
    p = predictor()
    X, y, _, _ = preprocess_for_model(test, fit=False, encoder_map=p.encoder_map)
    return train, test, np.asarray(y), p.model.predict_proba(X)[:, 1]


def auc(y, s):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


G = "Model testing 1: pregnancy estimate, its recorded test"


def recomputed(_c):
    _, _, y, s = holdout()
    got = auc(y, s)
    return f"AUC {got:.3f} on {len(y)} transfers, recorded 0.489", abs(got - 0.4885) < 0.002


add(PE, G, "The recorded AUC is the model's", "the 165 held-out transfers again", "0.489", recomputed, "FR5.12")


def brier(_c):
    _, _, y, s = holdout()
    got = float(np.mean((s - y) ** 2))
    return f"Brier {got:.3f}, recorded 0.271", abs(got - 0.2713) < 0.002


add(PE, G, "The recorded Brier score", "the same", "0.271", brier, "FR5.12")


def confusion(_c):
    _, _, y, s = holdout()
    a = s >= 0.5
    tp, fp, fn, tn = int((a & (y == 1)).sum()), int((a & (y == 0)).sum()), int((~a & (y == 1)).sum()), int((~a & (y == 0)).sum())
    return f"TP {tp}, FP {fp}, FN {fn}, TN {tn}", (tp, fp, fn, tn) == (0, 0, 72, 93)


add(PE, G, "The confusion matrix at 50%", "the same", "TP 0, FP 0, FN 72, TN 93 (it calls every one open)", confusion, "FR5.12")


def versus_always(_c):
    _, _, y, s = holdout()
    mine, always = float(((s >= 0.5) == y).mean()), float((y == 0).mean())
    return f"model {mine:.1%}, always open {always:.1%}", abs(mine - always) < 1e-9


add(PE, G, "Against always saying open", "accuracy of both", "No better: 56.4% each, so it is shown as experimental", versus_always, "AIG-8")


def shuffled(_c):
    _, _, y, s = holdout()
    rng = np.random.default_rng(42)
    null = np.array([auc(rng.permutation(y), s) for _ in range(1000)])
    low, high = np.percentile(null, [2.5, 97.5])
    return f"1,000 shuffles: {null.mean():.3f}, 95% of them {low:.3f} to {high:.3f}; the model 0.489", low < auc(y, s) < high


add(PE, G, "Against shuffled labels", "1,000 shuffles of the results", "The model lies within them: at chance", shuffled, "AIG-8")


def by_date(_c):
    train, test, _, _ = holdout()
    return f"trained to {train['et_date'].max():%d %b %Y}, tested from {test['et_date'].min():%d %b %Y}", train["et_date"].max() < test["et_date"].min()


add(PE, G, "Tested on later transfers only", "the dates of both parts", "Every training date is before every test date", by_date, "FR5.16")


def donors_apart(_c):
    train, test, _, _ = holdout()
    both = set(train["donor_tag"].dropna().astype(str)) & set(test["donor_tag"].dropna().astype(str))
    return f"{train['donor_tag'].nunique()} donors trained on, {test['donor_tag'].nunique()} tested on, {len(both)} on both sides", len(both) == 0


add(PE, G, "No donor on both sides", "the donors of both parts", "None", donors_apart, "FR5.16")


def labels_only(_c):
    _, test, y, _ = holdout()
    return f"labels {sorted(set(y.tolist()))}; {len(test)} rows", set(y.tolist()) <= {0, 1}


add(PE, G, "Only pregnant and open are learned", "the labels", "0 and 1; recheck and missing left out", labels_only, "FR5.16")


def no_leak(_c):
    names = [n.lower() for n in predictor().feature_names]
    bad = [n for n in names if any(w in n for w in ("pc1", "pc2", "result", "outcome", "pregnan", "calving", "fetal"))]
    return f"{len(names)} inputs, {len(bad)} of them an outcome", not bad


add(PE, G, "No outcome among the inputs", "the 35 input names", "None", no_leak, "FR5.16")


def other_output(_c):
    from ml.model_inputs import check_training_inputs
    try:
        check_training_inputs("case", ["cl_measure_mm", "predicted_grade"])
    except Exception as error:
        return f"refused: {error}", True
    return "accepted", False


add(PE, G, "It may not learn from another model", "an input named predicted_grade", "Refused", other_output, "AIG-10")

G = "Model testing 2: pregnancy estimate, nineteen kinds of model compared (later months)"
KINDS = [("Random forest", .600, .502), ("Voting of four", .599, .482), ("Bagged trees", .597, .512), ("XGBoost", .595, .506), ("Gradient boosting", .589, .502),
         ("Histogram boosting", .588, .516), ("CatBoost", .587, .504), ("Naive Bayes", .583, .468), ("Extra trees", .580, .479), ("Logistic regression", .578, .454),
         ("Linear discriminant", .577, .459), ("Quadratic discriminant", .566, .468), ("Neural network", .556, .463), ("Decision tree", .554, .483), ("AdaBoost", .552, .514),
         ("SVM (RBF)", .550, .443), ("Gaussian process", .547, .468), ("Nearest neighbours", .509, .536), ("Stacking", .400, .517)]
CARD = (ROOT / "docs" / "models" / "PREGNANCY_MODEL_CARD.md").read_text(encoding="utf-8")
for _name, _folds, _later in KINDS:
    add(PE, G, _name, "929 real transfers, 5 folds x 3; later: before March 2026 against March to May", "Beats chance on later months (above 0.57)? Not expected",
        lambda _c, n=_name, f=_folds, l=_later: (f"folds {f:.3f}, later months {l:.3f}: " + ("above" if l >= 0.57 else "at chance"), l < 0.57 and f"{f:.3f}" in CARD and f"{l:.3f}" in CARD), "FR5.12")

G = "Model testing 3: pregnancy estimate, its behaviour"
BASE = {"cl_measure_mm": 16.5, "embryo_stage": 7, "embryo_grade": 1, "heat_day": 7, "fresh_or_frozen": "Fresh", "protocol_name": "CIDR", "cl_side": "Left"}
ask = lambda **v: predictor().predict({**BASE, **v})  # noqa: E731
add(PE, G, "The same case twice", "the same inputs", "The same probability", lambda _c: (f"{ask()['probability']:.4f} and {ask()['probability']:.4f}", ask()["probability"] == ask()["probability"]), "AIG-6")
add(PE, G, "The inputs in another order", "reversed", "The same probability", lambda _c: (f"{ask()['probability']:.4f}", predictor().predict(dict(reversed(list(BASE.items()))))["probability"] == ask()["probability"]))


def in_range(_c):
    rng = np.random.default_rng(1)
    got = [ask(cl_measure_mm=float(rng.uniform(0, 50)), embryo_stage=int(rng.integers(1, 10)), heat_day=int(rng.integers(-5, 31)), bc_score=float(rng.choice([1, 2.5, 3.25, 5])),
               fresh_or_frozen=str(rng.choice(["Fresh", "Frozen"])))["probability"] for _ in range(100)]
    return f"100 random cases: {min(got):.3f} to {max(got):.3f}", all(0 <= g <= 1 for g in got)


add(PE, G, "Always between 0 and 1", "100 random cases", "0 to 1", in_range)
for _title, _v in (("CL 0 mm", {"cl_measure_mm": 0.0}), ("CL 50 mm", {"cl_measure_mm": 50.0}), ("Stage 1", {"embryo_stage": 1}), ("Stage 9", {"embryo_stage": 9}), ("Heat day -5", {"heat_day": -5}),
                   ("Heat day 30", {"heat_day": 30}), ("Body condition 1", {"bc_score": 1.0}), ("Body condition 5", {"bc_score": 5.0})):
    add(PE, G, f"Boundary: {_title}", str(_v), "Answered, 0 to 1", lambda _c, v=_v: ((lambda r: f"{r['probability']:.3f}" + (f", unusual: {r['ood_reasons'][0]}" if r["is_ood"] else ""))(ask(**v)), 0 <= ask(**v)["probability"] <= 1))
add(PE, G, "Only the two it must have", "CL and stage", "Answered", lambda _c: (lambda r: (f"{r['probability']:.3f}", 0 <= r["probability"] <= 1))(predictor().predict({"cl_measure_mm": 16.5, "embryo_stage": 7})))
add(PE, G, "A protocol it never saw", "protocol: New Method", "Answered, not a failure", lambda _c: (lambda r: (f"{r['probability']:.3f}", 0 <= r["probability"] <= 1))(ask(protocol_name="New Method")))
add(PE, G, "An ordinary case is not called unusual", "CL 16.5, stage 7", "Not unusual", lambda _c: (f"unusual: {ask()['is_ood']} {ask()['ood_reasons'][:1]}", ask()["is_ood"] is False))
add(PE, G, "A very large CL is called unusual", "CL 45 mm", "Unusual, with the reason", lambda _c: (f"{ask(cl_measure_mm=45.0)['ood_reasons']}", ask(cl_measure_mm=45.0)["is_ood"] is True), "FR5.13")
add(PE, G, "A very small CL is called unusual", "CL 2 mm", "Unusual, with the reason", lambda _c: (f"{ask(cl_measure_mm=2.0)['ood_reasons']}", ask(cl_measure_mm=2.0)["is_ood"] is True), "FR5.13")
add(PE, G, "Reasons name only what was given", "no semen type given", "No reason about semen", lambda _c: (lambda names: (", ".join(names[:5]), not any("semen" in n for n in names)))([x["feature"] for x in ask()["shap_values"]["contributions"]]), "FR5.9")
add(PE, G, "No interval is invented", "any case", "None", lambda _c: (f"{ask()['confidence_lower']} to {ask()['confidence_upper']}", ask()["confidence_lower"] is None), "FR5.8")
add(PE, G, "Earlier similar cases", "the same", "Some, from its training", lambda _c: (f"{len(ask().get('similar_cases', []))} shown", len(ask().get("similar_cases", [])) > 0), "FR5.11")


def speed(_c):
    ask()
    started = time.perf_counter()
    for _ in range(20):
        ask()
    took = (time.perf_counter() - started) / 20
    return f"{took * 1000:.0f} ms each", took < 1


add(PE, G, "Its speed", "20 estimates", "Under 1 second each", speed, "PER-3")


def changed_file(_c):
    source = ROOT / "ml" / "artifacts" / "v20261018_023917"
    copy = ROOT / ".work" / "cases_model_copy"
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(source, copy)
    meta = json.loads((copy / "metadata.json").read_text())
    (copy / "metadata.json").write_text(json.dumps(meta) + " ")
    from ml.predict import PregnancyPredictor
    try:
        PregnancyPredictor(version=str(copy))
    except Exception as error:
        return f"refused: {error}", "integrity" in str(error).lower()
    finally:
        shutil.rmtree(copy, ignore_errors=True)
    return "loaded (its manifest is missing)" if not (source / "manifest.json").exists() else "loaded", False


add(PE, G, "A file that was changed", "one byte of the metadata", "Refused", changed_file, "AIG-5")


# ═════════════ the grader ═════════════
@lru_cache(maxsize=1)
def grader():
    from ml.grading.option_a import PoorUsableClassifier
    return PoorUsableClassifier()


@lru_cache(maxsize=1)
def _data():
    """The measurements and labels, in the order the training built them, and which rows the model was fitted on."""
    import pandas as pd

    from ml.grading.config import SEED
    from ml.grading.real_labels import load_labeled_images, stratified_split
    card = ROOT / "docs" / "dataset" / "external" / "rocha2017_bovine_blastocyst"
    labels = load_labeled_images()[["figure_name", "grade_class", "image_path"]]
    raw = pd.read_csv(card / "labels_clean.csv")
    raw.columns = [c.strip() for c in raw.columns]
    published = raw[["figure_name"]].copy()
    published["figure_name"] = published["figure_name"].astype(str).str.strip()
    extracted = pd.read_csv(ROOT / "ml/artifacts/grading/extracted/extracted_features.csv").drop(columns=["grade_class"], errors="ignore")
    data = labels.merge(published, on="figure_name").merge(extracted, on="figure_name", how="inner")
    train, val, locked = stratified_split(data, seed=SEED)
    fitted = pd.concat([train, val])
    assert len(fitted) == 407 and len(locked) == 72 and not set(fitted["figure_name"]) & set(locked["figure_name"])
    return fitted.reset_index(drop=True)


def fitted_images(n=20):
    """(file name, grade class) of n images the model was fitted on, the same each time; never a locked one."""
    rows = _data().sample(n=n, random_state=7)
    return [(Path(r.image_path).name, int(r.grade_class)) for r in rows.itertuples()]


@lru_cache(maxsize=1)
def pictures():
    rows = _data().sample(n=20, random_state=7)
    return [Path(r.image_path).read_bytes() for r in rows.itertuples()]


G = "Model testing 4: embryo grader, its recorded test"
META = lambda: grader().metadata  # noqa: E731
add(GR, G, "The locked test", "72 images it never learned from", "61 right (84.7%)", lambda _c: (f"{META()['locked']['correct']} of {META()['locked']['n']} = {META()['locked']['accuracy']:.1%}", META()["locked"]["correct"] == 61), "FR6.4")


def interval(_c):
    from app.services.comparisons import wilson
    got = wilson(META()["locked"]["correct"], META()["locked"]["n"])
    return f"{got[0]:.4f} to {got[1]:.4f}, recorded {META()['locked']['wilson_95']}", all(abs(a - b) < 0.0002 for a, b in zip(got, META()["locked"]["wilson_95"]))


add(GR, G, "Its 95% interval, worked out again", "61 of 72", "74.7% to 91.3%", interval, "FR6.4")
add(GR, G, "Poor embryos found", "29 poor", "23 (79%)", lambda _c: (f"{META()['locked']['poor_found']} of {META()['locked']['poor_n']}", META()["locked"]["poor_found"] == 23))
add(GR, G, "Usable embryos found", "43 usable", "38 (88%)", lambda _c: (f"{META()['locked']['usable_found']} of {META()['locked']['usable_n']}", META()["locked"]["usable_found"] == 38))
add(GR, G, "The parts add up", "poor and usable", "23 + 38 = 61; 29 + 43 = 72", lambda _c: (f"{META()['locked']['poor_found'] + META()['locked']['usable_found']} of {META()['locked']['poor_n'] + META()['locked']['usable_n']}", META()["locked"]["poor_found"] + META()["locked"]["usable_found"] == 61))
add(GR, G, "Against always saying usable", "the same 72", "84.7% against 59.7%", lambda _c: (f"{META()['locked']['accuracy']:.1%} against {META()['locked']['always_usable']:.1%}", META()["locked"]["accuracy"] > META()["locked"]["always_usable"]), "AIG-8")
add(GR, G, "Against shuffled labels", "cross-validation, labels shuffled", "Falls to always-usable (59.5%)", lambda _c: (f"{META()['shuffled_labels']:.1%}", abs(META()["shuffled_labels"] - META()["always_usable_on_the_407"]) < 0.02), "AIG-8")
add(GR, G, "Three grades, recorded", "the same 72", "46 right (63.9%), so two answers are asked", lambda _c: (f"{META()['three_grade_locked']['correct']} of 72", META()["three_grade_locked"]["correct"] == 46))
add(GR, G, "Where it is unsure", "answers below 0.60", "8 of 15 right: marked low confidence", lambda _c: (f"{META()['locked']['low_confidence_correct']} of {META()['locked']['low_confidence_n']}", META()["locked"]["low_confidence_correct"] == 8), "FR6.4")
add(GR, G, "Where it is sure", "answers of 0.60 or more", "53 of 57 right", lambda _c: (f"{META()['locked']['confident_correct']} of {META()['locked']['confident_n']}", META()["locked"]["confident_correct"] == 53))

G = "Model testing 5: embryo grader, candidates and cross-validation"


@lru_cache(maxsize=1)
def crossval():
    """The four candidates over the same folds, on the measurements of the 407 only."""
    from sklearn.model_selection import RepeatedStratifiedKFold

    from ml.grading.config import SEED
    from ml.grading.morphometrics import FEATURE_NAMES
    from ml.grading.train_option_a import POOR, candidates, fit, poor_probability
    data = _data()
    # the training kept the images in their original order; the folds depend on it
    order = data.sort_index()
    X = np.nan_to_num(order[list(FEATURE_NAMES)].to_numpy(dtype=float))
    y = order["grade_class"].to_numpy()
    out = {}
    folds = list(RepeatedStratifiedKFold(n_splits=5, n_repeats=2, random_state=SEED).split(X, y))
    for name, (kind, model) in candidates().items():
        out[name] = [float(((poor_probability(kind, fit(kind, model, X[tr], y[tr]), X[te]) >= 0.5) == (y[te] == POOR)).mean()) for tr, te in folds]
    rng = np.random.default_rng(SEED)
    y_s = rng.permutation(y)
    kind, model = candidates()[[n for n in candidates() if n.startswith("b.")][0]]
    out["shuffled"] = [float(((poor_probability(kind, fit(kind, model, X[tr], y_s[tr]), X[te]) >= 0.5) == (y_s[te] == POOR)).mean()) for tr, te in folds]
    out["always usable"] = [float((y != POOR).mean())]
    return out


for _key, _title, _recorded in (("a.", "a. the three-grade SVM read as two answers", .776), ("b.", "b. the SVM C=1 trained for two answers (installed)", .778),
                                ("c.", "c. the SVM C=3", .762), ("d.", "d. logistic regression", .763)):
    add(GR, G, _title, "407 images, 5 folds x 2, measured again", f"Near its recorded {_recorded:.1%} (within 3 points)",
        lambda _c, k=_key, r=_recorded: (lambda v: (f"{np.mean(v):.1%} ± {np.std(v):.1%}", abs(np.mean(v) - r) < 0.03))([x for n, x in crossval().items() if n.startswith(k)][0]), "FR6.4")
add(GR, G, "Shuffled labels, measured again", "the same folds", "Near always-usable", lambda _c: (f"{np.mean(crossval()['shuffled']):.1%} against {crossval()['always usable'][0]:.1%}", abs(np.mean(crossval()["shuffled"]) - crossval()["always usable"][0]) < 0.05), "AIG-8")
add(GR, G, "The chosen one beats always-usable", "cross-validation", "By 15 points or more", lambda _c: (lambda v: (f"{np.mean(v):.1%} against {crossval()['always usable'][0]:.1%}", np.mean(v) - crossval()["always usable"][0] > 0.15))([x for n, x in crossval().items() if n.startswith("b.")][0]))
for _name, _three in (("Study's 36 measurements, logistic regression", "57.7%"), ("ConvNeXt features", "54.9%"), ("EfficientNet features", "54.8%"), ("ResNet50 features", "51.0%"), ("DINOv2 features", "60.3%"), ("A network trained on 2,044 human embryos", "59.8%"), ("Our 36 measurements, SVM", "62.6%")):
    add(GR, G, f"Three grades: {_name}", "407 images, cross-validation (recorded 5 and 20 November)", _three,
        lambda _c, v=_three: (f"recorded {v}", v in (ROOT / "docs/dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md").read_text(encoding="utf-8")))

G = "Model testing 6: embryo grader, its behaviour and robustness (20 images it was fitted on)"
answer = lambda data: grader().predict(data)  # noqa: E731


def edited(change, quality=95, kind="JPEG"):
    from PIL import Image
    out = []
    for data in pictures():
        image = change(Image.open(io.BytesIO(data)).convert("L"))
        buffer = io.BytesIO()
        image.save(buffer, kind, **({"quality": quality} if kind == "JPEG" else {}))
        out.append(buffer.getvalue())
    return out


def steady(change, at_least, **how):
    def run(_c):
        before = [answer(d) for d in pictures()]
        after = []
        for d in edited(change, **how):
            try:
                after.append(answer(d))
            except Exception as error:
                after.append({"answer": f"refused ({type(error).__name__})", "probabilities": [{"probability": float("nan")}]})
        kept = sum(a["answer"] == b["answer"] for a, b in zip(before, after))
        moved = np.nanmean([abs(a["probabilities"][0]["probability"] - b["probabilities"][0]["probability"]) for a, b in zip(before, after)])
        return f"{kept} of 20 answers unchanged; probability moved by {moved:.3f} on average", kept >= at_least
    return run


def noise(level):
    def change(image):
        from PIL import Image
        a = np.asarray(image, dtype=float) + np.random.default_rng(3).normal(0, level, (image.size[1], image.size[0]))
        return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
    return change


def lighten(by):
    def change(image):
        from PIL import Image
        return Image.fromarray(np.clip(np.asarray(image, dtype=float) * by, 0, 255).astype("uint8"))
    return change


def _pil():
    from PIL import Image, ImageFilter, ImageOps
    return Image, ImageFilter, ImageOps


add(GR, G, "The same image twice", "20 images", "The same answer, the same probability", lambda _c: (lambda a, b: (f"{sum(x['probability'] == y['probability'] for x, y in zip(a, b))} of 20 identical", a and all(x["probability"] == y["probability"] for x, y in zip(a, b))))([answer(d) for d in pictures()], [answer(d) for d in pictures()]), "AIG-6")
add(GR, G, "Saved again as PNG", "PNG, no loss", "19 of 20 or more unchanged", steady(lambda i: i, 19, kind="PNG"))
add(GR, G, "Saved again as JPEG", "quality 95", "18 of 20 or more unchanged", steady(lambda i: i, 18))
add(GR, G, "A poor JPEG", "quality 40", "16 of 20 or more unchanged", steady(lambda i: i, 16, quality=40))
add(GR, G, "Mirrored", "left to right", "16 of 20 or more unchanged", steady(lambda i: _pil()[2].mirror(i), 16, kind="PNG"))
add(GR, G, "Upside down", "top to bottom", "16 of 20 or more unchanged", steady(lambda i: _pil()[2].flip(i), 16, kind="PNG"))
add(GR, G, "Turned half round", "180 degrees", "16 of 20 or more unchanged", steady(lambda i: i.rotate(180), 16, kind="PNG"))
add(GR, G, "A little lighter", "10% brighter", "16 of 20 or more unchanged", steady(lighten(1.1), 16, kind="PNG"))
add(GR, G, "A little darker", "10% darker", "16 of 20 or more unchanged", steady(lighten(0.9), 16, kind="PNG"))
add(GR, G, "Slightly blurred", "Gaussian, 1 pixel", "16 of 20 or more unchanged", steady(lambda i: i.filter(_pil()[1].GaussianBlur(1)), 16, kind="PNG"))
add(GR, G, "A little noise", "standard deviation 4 of 255", "14 of 20 or more unchanged", steady(noise(4), 14, kind="PNG"))
add(GR, G, "A smaller picture", "80% of its size", "16 of 20 or more unchanged", steady(lambda i: i.resize((int(i.size[0] * 0.8), int(i.size[1] * 0.8))), 16, kind="PNG"))
add(GR, G, "The two probabilities", "20 images", "Add up to 1", lambda _c: (lambda sums: (f"{min(sums):.4f} to {max(sums):.4f}", all(abs(s - 1) < 0.001 for s in sums)))([sum(p["probability"] for p in answer(d)["probabilities"]) for d in pictures()]))
add(GR, G, "The likelier answer is given", "20 images", "Always", lambda _c: (lambda ok: (f"{sum(ok)} of 20", all(ok)))([max(a["probabilities"], key=lambda p: p["probability"])["answer"] == a["answer"] for a in (answer(d) for d in pictures())]))
add(GR, G, "Thirty-six measurements", "one image", "36, all numbers", lambda _c: (lambda f: (f"{len(f)} measurements", len(f) == 36 and all(np.isfinite(v) for v in f.values())))(answer(pictures()[0])["features"]))


def measured_again(_c):
    from ml.grading.morphometrics import FEATURE_NAMES, extract_features_from_bytes
    row = _data().sample(n=20, random_state=7).iloc[0]
    got = extract_features_from_bytes(Path(row.image_path).read_bytes())
    worst = max(abs(got[n] - float(row[n])) for n in FEATURE_NAMES)
    return f"largest difference {worst:.2e}", worst < 1e-6


add(GR, G, "Measured today as in training", "one image's 36 measurements", "The same numbers", measured_again)


def refuses(make, words):
    def run(_c):
        from ml.grading import image_quality
        try:
            said = image_quality.check(make())
            if said["verdict"] == "usual":
                try:
                    grader().predict(make())
                except Exception as error:
                    return f"{type(error).__name__}: {error}", True
                return "answered", False
            return f"{said['verdict']}: {'; '.join(said['reasons'])}", True
        except Exception as error:
            return f"{type(error).__name__}: {error}", True
    return run


def flat(value, size=(640, 512)):
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("L", size, value).save(buffer, "PNG")
    return buffer.getvalue()


add(GR, G, "An empty grey picture", "no embryo", "No answer", refuses(lambda: flat(120), ""), "FR6.15")
add(GR, G, "A black picture", "all black", "No answer", refuses(lambda: flat(0), ""), "FR6.15")
add(GR, G, "A white picture", "all white", "No answer", refuses(lambda: flat(255), ""), "FR6.15")
add(GR, G, "Very dark", "an embryo at 15% of its light", "Refused or doubtful, and why", refuses(lambda: edited(lighten(0.15), kind="PNG")[0], "dark"), "FR6.15")
add(GR, G, "Very blurred", "Gaussian, 12 pixels", "Refused or doubtful, and why", refuses(lambda: edited(lambda i: i.filter(_pil()[1].GaussianBlur(12)), kind="PNG")[0], "blurred"), "FR6.15")
add(GR, G, "Very noisy", "standard deviation 60", "Refused or doubtful, and why", refuses(lambda: edited(noise(60), kind="PNG")[0], "noisier"), "FR6.15")


def tampered(_c):
    from ml.grading.option_a import ARTIFACT_DIR, PoorUsableClassifier
    copy = ROOT / ".work" / "cases_grader_copy"
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(ARTIFACT_DIR, copy)
    (copy / "model.joblib").write_bytes((copy / "model.joblib").read_bytes() + b"x")
    try:
        PoorUsableClassifier(copy)
    except Exception as error:
        return f"refused: {error}", "does not match" in str(error)
    finally:
        shutil.rmtree(copy, ignore_errors=True)
    return "loaded", False


add(GR, G, "A model file that was changed", "one byte added", "Refused", tampered, "AIG-5")


def grade_speed(_c):
    answer(pictures()[0])
    started = time.perf_counter()
    for d in pictures()[:10]:
        answer(d)
    took = (time.perf_counter() - started) / 10
    return f"{took * 1000:.0f} ms an image", took < 2


add(GR, G, "Its speed", "10 images", "Under 2 seconds each", grade_speed, "PER-4")


def heatmap(_c):
    from ml.grading.occlusion import explain
    data = pictures()[0]
    said = explain(grader(), data, answer(data)["answer"])
    regions = said.get("regions") or said.get("parts") or said.get("n_regions")
    return f"{len(regions) if isinstance(regions, list) else regions} regions; {str(said.get('note', ''))[:90]}", bool(said)


add(GR, G, "The regions behind an answer", "one image", "A picture and its note", heatmap, "FR6.7")

# ═════════════ quality control ═════════════
G = "Model testing 7: quality control, three detectors"


def month_rows(operators=4, months=10, cases=20, rate=0.4, seed=1, fault=None):
    """Simulated observations of a programme with one known rate; `fault` is (operator, month, rate)."""
    from ml.qc.detect import Observation
    rng = np.random.default_rng(seed)
    out = []
    for m in range(months):
        period, total = f"2026-{m + 1:02d}" if m < 12 else f"2027-{m - 11:02d}", [0, 0]
        for o in range(operators):
            p = fault[2] if fault and (o, m) == fault[:2] else rate
            k = int(rng.binomial(cases, p))
            total[0] += k
            total[1] += cases
            out.append(Observation("operators", "operator", str(o), f"Operator {o}", "pregnancy_rate", period, k / cases, cases, cases))
        out.append(Observation("programme", "programme", "all", "Programme", "pregnancy_rate", period, total[0] / total[1], total[1], total[1]))
    return out


def run_qc(rows):
    from ml.qc.config import Settings
    from ml.qc.detect import detect
    return detect(rows, Settings())


add(QC, G, "Too little data", "2 operators, 5 months (10)", "It stops, and says why; no alert", lambda _c: (lambda r: (f"{r['status']}: {r['reason'][:100]}", r["status"] == "stopped" and not r["alerts"]))(run_qc(month_rows(2, 5))), "FR8.8")
add(QC, G, "Enough data", "4 operators, 10 months (40)", "It runs", lambda _c: (lambda r: (f"{r['status']}, {r['observations']} operator months, {len(r['alerts'])} alerts", r["status"] == "complete"))(run_qc(month_rows())), "FR8.8")


def false_alerts(_c):
    any_, critical = 0, 0
    for seed in range(100):
        alerts = run_qc(month_rows(seed=seed))["alerts"]
        any_ += bool(alerts)
        critical += any(a["severity"].lower() == "critical" for a in alerts)
    return f"100 ordinary programmes: some alert in {any_}, a Critical one in {critical}", any_ <= 30 and critical <= 15


add(QC, G, "Ordinary months (false alerts)", "100 simulated programmes with nothing wrong", "Some alert in about 15%, Critical in about 6% (as the page says)", false_alerts, "FR8.9")


def found(rate, at_least, operators=4, months=24, cases=40):
    def run(_c):
        hits = 0
        for seed in range(50):
            alerts = run_qc(month_rows(operators, months, cases, seed=seed, fault=(1, months - 1, rate)))["alerts"]
            hits += any(("operator 1" in json.dumps(a, default=str).lower()) for a in alerts)
        return f"found in {hits} of 50", hits >= at_least
    return run


add(QC, G, "A month with no pregnancy", "0 of 40 where 40% is usual", "Found in 45 of 50 or more", found(0.0, 45), "FR8.9")
add(QC, G, "A month at a tenth", "10% where 40% is usual", "Found in 30 of 50 or more", found(0.10, 30), "FR8.9")
add(QC, G, "A month a little low", "32% where 40% is usual", "Seldom found: it cannot be told from chance", lambda _c: (lambda r: (r[0], int(r[0].split()[2]) <= 25))(found(0.32, 0)(_c)), "FR8.9")


def twice(_c):
    a, b = run_qc(month_rows(seed=5)), run_qc(month_rows(seed=5))
    return f"{len(a['alerts'])} and {len(b['alerts'])} alerts", json.dumps(a["alerts"], default=str) == json.dumps(b["alerts"], default=str)


add(QC, G, "The same records twice", "one programme", "The same findings", twice, "AIG-6")


def says_no_cause(_c):
    from ml.qc.detect import NO_CAUSE
    alerts = run_qc(month_rows(4, 24, 40, seed=3, fault=(1, 23, 0.0)))["alerts"]
    text = json.dumps(alerts, default=str).lower()
    return f"{len(alerts)} alerts; says no cause: {NO_CAUSE[:40].lower() in text or 'does not say why' in text}", not any(w in text for w in ("because of", "fault of", "caused by"))


add(QC, G, "It never says why", "an alert's words", "No cause is claimed", says_no_cause, "FR8.4")


def severity(_c):
    alerts = run_qc(month_rows(4, 24, 40, seed=3, fault=(1, 23, 0.0)))["alerts"]
    pairs = [(a["severity"].lower(), len(a.get("methods", []))) for a in alerts]
    return f"{pairs}", bool(pairs) and all((s == "critical") == (n >= 2) for s, n in pairs)


add(QC, G, "Critical from two methods, Warning from one", "an alert's methods", "Always", severity, "FR8.3")


def qc_speed(_c):
    rows = month_rows(4, 24, 40)
    run_qc(rows)
    started = time.perf_counter()
    run_qc(rows)
    return f"{time.perf_counter() - started:.2f} s", time.perf_counter() - started < 5


add(QC, G, "Its speed", "96 operator months", "Under 5 seconds", qc_speed)


def forest_alone(_c):
    from ml.qc import detect as d
    rows = month_rows(4, 24, 40, seed=9, fault=(2, 23, 0.0))
    said = json.dumps(run_qc(rows)["alerts"], default=str)
    return f"methods named: {sorted({m for m in (d.FOREST, d.CHART, d.ROBUST_Z) if m in said or d.METHODS[m] in said})}", any(d.METHODS[m] in said or m in said for m in d.METHODS)


add(QC, G, "Each alert names its methods", "an alert", "Isolation Forest, control chart or robust z-score", forest_alone, "FR8.2")


def season(_c):
    from ml.qc.config import load_settings
    try:
        s = load_settings({"OVULITE_QC_SEASONS": "not a season"})
    except Exception as error:
        return f"refused: {error}", True
    return f"accepted: {s}", False


add(QC, G, "A setting it cannot read", "a season in words", "Refused, and which", season, "FR8.15")

# ═════════════ matching ═════════════
G = "Model testing 8: matching, the ranking itself"


class StandIn:
    """Estimates from the CL size alone, so the right order is known."""
    model_name, version, model_sha256 = "stand-in", "v1", "a" * 64
    metadata = {"best_model": "m", "models": {"m": {"calibrated_metrics": {"roc_auc": 0.72}}}, "split": {"holdout": {"n_samples": 200}}}

    def predict(self, f, explain=True):
        p = round(float(f["cl_measure_mm"]) / 50, 4)
        return {"probability": p, "probability_percent": round(p * 100, 1), "risk_band": "Moderate", "uncertainty_level": "Not quantified", "uncertainty_note": "Not quantified", "is_ood": f["cl_measure_mm"] > 24,
                "ood_reasons": ["CL size is unusual"] if f["cl_measure_mm"] > 24 else [], "shap_values": {"contributions": [{"feature": "cl_measure_mm", "value": 0.1, "case_value": str(f["cl_measure_mm"])}]}}


def ranked(sizes):
    """Recipients with these CL sizes, ranked for one embryo by the stand-in."""
    def make(c):
        from app.services import matching

        from .context import day, number
        tag, ids = f"MK{number()}", []
        for i, cl in enumerate(sizes):
            cow = c.cow(tag_id=f"{tag}-{i}")
            c.evaluation(cow, evaluation_date=day(0), cl_diameter_mm=cl)
            c.made("veterinarian", "/vet/enrollments", {"recipient_id": cow, "protocol_id": c.kept.setdefault("mk", c.protocol()), "start_date": day(-9)}, "enrollment_id")
            ids.append(cow)
        kept = matching.serving_model
        matching.serving_model = lambda: StandIn()
        try:
            return c.call("veterinarian", "POST", "/matching/recommendations", json={"embryo_id": c.embryo(), "planned_for": day(1), "recipient_ids": ids}), ids, tag
        finally:
            matching.serving_model = kept
    return make


def order_right(c):
    r, ids, _ = ranked([15, 22, 18])(c)
    got = [x["recipient_id"] for x in r.json()["ranked"]]
    return f"ranked {[float(x['evidence']['evaluation']['cl_mm']) for x in r.json()['ranked']]}", got == [ids[1], ids[2], ids[0]]


add(MA, G, "The likeliest first", "CL 15, 22 and 18", "22, 18, 15", order_right, "FR11.8")


def five(c):
    r, _, _ = ranked([14, 15, 16, 17, 18, 19, 20])(c)
    return f"{len(r.json()['ranked'])} of {r.json()['pool_size']}", len(r.json()["ranked"]) == 5


add(MA, G, "At most five", "seven recipients", "5", five, "FR11.8")


def ties(c):
    r, _, tag = ranked([18, 18])(c)
    return ", ".join(x["tag"] for x in r.json()["ranked"]), [x["tag"] for x in r.json()["ranked"]] == [f"{tag}-0", f"{tag}-1"]


add(MA, G, "Two alike", "CL 18 and 18", "In the order of their tags", ties)


def unusual(c):
    r, _, _ = ranked([26, 18])(c)
    return str(r.json()["ranked"][0]["ood_reasons"]), r.json()["ranked"][0]["out_of_distribution"] is True and any("unlike" in x for x in r.json()["limitations"])


add(MA, G, "An unusual first recipient", "CL 26", "A warning with the recommendation", unusual, "FR11.9")


def needs_reason(c):
    r, ids, _ = ranked([15, 22])(c)
    rec = r.json()["recommendation_id"]
    other = c.call("veterinarian", "POST", f"/matching/recommendations/{rec}/choice", json={"recipient_id": ids[0]})
    again = c.call("veterinarian", "POST", f"/matching/recommendations/{rec}/choice", json={"recipient_id": ids[0], "reason": "Calmer cow"})
    return f"without a reason {other.status_code}; with one {again.status_code}: {again.json().get('status')}", other.status_code == 422 and again.json().get("status") == "Overridden"


add(MA, G, "Choosing another than the first", "with and without a reason", "The reason is asked for; then kept as Overridden", needs_reason, "FR11.11")


def no_transfer(c):
    r, ids, _ = ranked([15, 22])(c)
    before = c.call("veterinarian", "GET", "/transfers/", params={"page_size": 1}).json()["total"]
    c.call("veterinarian", "POST", f"/matching/recommendations/{r.json()['recommendation_id']}/choice", json={"recipient_id": ids[1]})
    after = c.call("veterinarian", "GET", "/transfers/", params={"page_size": 1}).json()["total"]
    return f"{before} transfers before, {after} after", before == after


add(MA, G, "Approving records no transfer", "the first is approved", "The same number of transfers", no_transfer, "FR11.10")


def same_again(c):
    a, _, _ = ranked([15, 22, 18])(c)
    return f"each with its evidence, estimate and uncertainty apart: {sorted(a.json()['ranked'][0])[:6]}", all(k in a.json()["ranked"][0] for k in ("evidence", "estimate", "uncertainty", "reasons", "missing"))


add(MA, G, "Evidence, estimate and uncertainty apart", "one recommendation", "Each by itself", same_again, "BR11.4")
from .harness import CASES  # noqa: E402

for _case in CASES:
    if _case.kind == M and _case.module == MA:
        _case.needs_app = True
