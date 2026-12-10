#!/usr/bin/env python3
"""
Baseline for Kaggle Playground Series S6E12: predict the probability of attrition,
scored by ROC AUC.

LightGBM with stratified K-fold CV. It prints the AUC of each fold and the
out-of-fold (OOF) AUC, writes submission.csv, and saves the OOF and test
predictions so later models can be blended with this one.

Ways to run it:

  Kaggle notebook, one cell: paste this whole file into a cell and run it.
      It finds the competition files under /kaggle/input by itself.
      To add the original dataset, set ORIG_PATH below first.

  Kaggle notebook, as a file, or on your own machine:
      python s6e12_baseline.py
      python s6e12_baseline.py --data-dir path/to/csvs
      python s6e12_baseline.py --orig path/to/original.csv

The ID and target column names are read from sample_submission.csv, so nothing
is hard-coded. The target may be 0/1, True/False or Yes/No.
"""
import argparse
import glob
import inspect
import os
import re
import sys
import time

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

# ---- Settings you can edit when pasting into a notebook cell -----------------
DATA_DIR = None    # None: look in the current folder, then under /kaggle/input
ORIG_PATH = None   # path to the original public dataset CSV, or None to skip it
OUT_DIR = "."      # where submission.csv and the prediction files go
FOLDS = 5
SEED = 42
LEARNING_RATE = 0.05
# ------------------------------------------------------------------------------

POSITIVE = {"1", "1.0", "yes", "y", "true", "t"}
NEGATIVE = {"0", "0.0", "no", "n", "false", "f"}
NEEDED = ("train.csv", "test.csv", "sample_submission.csv")


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--data-dir", default=DATA_DIR, help="folder with train.csv, test.csv, sample_submission.csv")
    p.add_argument("--orig", default=ORIG_PATH, help="original dataset CSV, added to the training folds only")
    p.add_argument("--out-dir", default=OUT_DIR)
    p.add_argument("--folds", type=int, default=FOLDS)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--lr", type=float, default=LEARNING_RATE, help="LightGBM learning rate")
    p.add_argument("--target", default=None, help="target column; default: 2nd column of sample_submission.csv")
    # parse_known_args: a notebook kernel passes its own "-f kernel.json", which must not stop the run.
    args, _ = p.parse_known_args()
    return args


def find_data_dir(given):
    if given:
        missing = [f for f in NEEDED if not os.path.exists(os.path.join(given, f))]
        if missing:
            sys.exit(f"{given} is missing {missing}")
        return given
    candidates = ["."] + sorted({os.path.dirname(p) for p in glob.glob("/kaggle/input/**/sample_submission.csv", recursive=True)})
    for d in candidates:
        if all(os.path.exists(os.path.join(d, f)) for f in NEEDED):
            return d
    sys.exit("Could not find train.csv, test.csv and sample_submission.csv. Pass --data-dir (or set DATA_DIR).")


def is_categorical(s):
    """Any column that is not numeric is treated as categorical.

    pandas 3 reads text columns as the "str" dtype; older pandas used "object".
    Checking for "object" alone misses every text column on pandas 3, so this
    checks for "not numeric" instead, which catches str, object and category.
    """
    return not pd.api.types.is_numeric_dtype(s)


def encode_target(s, where):
    """Turn a 0/1, True/False or Yes/No column into 0/1 floats (NaN stays NaN)."""
    if pd.api.types.is_bool_dtype(s):
        return s.astype(float)
    if pd.api.types.is_numeric_dtype(s):
        bad = sorted(set(s.dropna().unique()) - {0, 1})
        if bad:
            sys.exit(f"The target in {where} has values other than 0 and 1: {bad[:10]}")
        return s.astype(float)
    low = s.astype("string").str.strip().str.lower()
    unknown = sorted(set(low.dropna()) - POSITIVE - NEGATIVE)
    if unknown:
        sys.exit(f"The target in {where} has values I can't map to 0/1: {unknown[:10]}")
    out = pd.Series(np.nan, index=s.index)
    out[low.isin(POSITIVE).fillna(False).astype(bool)] = 1.0
    out[low.isin(NEGATIVE).fillna(False).astype(bool)] = 0.0
    return out


def norm_name(c):
    return re.sub(r"[^a-z0-9]", "", str(c).lower())


def load_orig(path, features, target):
    """Read the original dataset and line its columns up with the competition's.

    Names are matched ignoring case, spaces and punctuation, so "Work Mode"
    matches "work_mode". Columns the competition doesn't have are dropped;
    competition columns the original lacks are left empty (NaN).
    """
    orig = pd.read_csv(path)
    by_norm = {norm_name(c): c for c in orig.columns}
    wanted = list(features) + [target]
    found = {c: by_norm[norm_name(c)] for c in wanted if norm_name(c) in by_norm}
    if target not in found:
        sys.exit(f"The original dataset has no column matching the target '{target}'. Its columns: {list(orig.columns)}")
    missing = [c for c in features if c not in found]
    dropped = [c for c in orig.columns if c not in found.values()]
    out = pd.DataFrame({c: orig[found[c]] if c in found else np.nan for c in wanted})
    out[target] = encode_target(out[target], "the original dataset")
    n_before = len(out)
    out = out[out[target].notna()].reset_index(drop=True)
    print(f"Original dataset: {len(out):,} rows used ({n_before - len(out):,} dropped for a missing target), "
          f"positive rate {out[target].mean():.3f}")
    if missing:
        print(f"  Competition columns not in the original (left empty): {missing}")
    if dropped:
        print(f"  Original columns not in the competition (ignored): {dropped}")
    return out


def prepare_features(frames, features, cat_cols):
    """Give each categorical column the same category list in every frame, so
    LightGBM codes a value the same way in train, test and the original data."""
    frames = [f.copy() for f in frames]
    for c in features:
        if c in cat_cols:
            allv = pd.concat([f[c] for f in frames], ignore_index=True).astype("string")
            cats = sorted(allv.dropna().unique())
            for f in frames:
                f[c] = pd.Categorical(f[c].astype("string"), categories=cats)
        else:
            for f in frames:
                if not pd.api.types.is_numeric_dtype(f[c]):
                    f[c] = pd.to_numeric(f[c], errors="coerce")
                elif pd.api.types.is_bool_dtype(f[c]):
                    f[c] = f[c].astype(float)
    return frames


def eval_kwargs(X_va, y_va):
    """LightGBM 4.7 renamed eval_set to eval_X/eval_y; Kaggle may run an older one."""
    if "eval_X" in inspect.signature(lgb.LGBMClassifier.fit).parameters:
        return {"eval_X": (X_va,), "eval_y": (y_va,)}
    return {"eval_set": [(X_va, y_va)]}


def main():
    args = parse_args()
    t0 = time.time()
    data_dir = find_data_dir(args.data_dir)
    train = pd.read_csv(os.path.join(data_dir, "train.csv"))
    test = pd.read_csv(os.path.join(data_dir, "test.csv"))
    sub = pd.read_csv(os.path.join(data_dir, "sample_submission.csv"))

    id_col = sub.columns[0]
    target = args.target or sub.columns[1]
    if target not in train.columns:
        match = [c for c in train.columns if c.lower() == target.lower()]
        if not match:
            sys.exit(f"Target '{target}' is not in train.csv. Columns: {list(train.columns)}")
        target = match[0]
    if id_col not in train.columns or id_col not in test.columns:
        sys.exit(f"ID column '{id_col}' (from sample_submission.csv) is missing from train.csv or test.csv")

    features = [c for c in train.columns if c not in (id_col, target)]
    missing_in_test = [c for c in features if c not in test.columns]
    if missing_in_test:
        sys.exit(f"These train columns are not in test.csv: {missing_in_test}")

    y_all = encode_target(train[target], "train.csv")
    if y_all.isna().any():
        print(f"Dropping {int(y_all.isna().sum()):,} train rows with no target")
        train = train[y_all.notna()].reset_index(drop=True)
        y_all = y_all[y_all.notna()].reset_index(drop=True)
    y = y_all.astype(int).to_numpy()

    cat_cols = [c for c in features if is_categorical(train[c])]

    print(f"Data folder: {data_dir}")
    print(f"pandas {pd.__version__}, LightGBM {lgb.__version__}")
    print(f"train {train.shape}, test {test.shape}; ID '{id_col}', target '{target}', "
          f"positive rate {y.mean():.4f}")
    print(f"{len(features)} features, {len(cat_cols)} categorical:")
    for c in cat_cols:
        print(f"  {c}: {train[c].nunique():,} values")
    na = train[features].isna().sum()
    na = na[na > 0]
    if len(na):
        print("Columns with missing values in train: " + ", ".join(f"{c} ({n:,})" for c, n in na.items()))

    orig = load_orig(args.orig, features, target) if args.orig else None

    frames = [train[features], test[features]] + ([orig[features]] if orig is not None else [])
    frames = prepare_features(frames, features, cat_cols)
    X, X_test = frames[0], frames[1]
    if orig is not None:
        X_orig, y_orig = frames[2], orig[target].astype(int).to_numpy()
        for c in cat_cols:
            unseen = set(X_orig[c].dropna().unique()) - set(train[c].dropna().astype("string").unique())
            if unseen:
                print(f"  Warning: '{c}' in the original has values not in train: {sorted(unseen)[:5]}")

    params = dict(
        objective="binary", learning_rate=args.lr, n_estimators=10000,
        num_leaves=31, min_child_samples=50, subsample=0.8, subsample_freq=1,
        colsample_bytree=0.7, reg_lambda=1.0, random_state=args.seed,
        n_jobs=-1, verbose=-1,
    )

    oof = np.zeros(len(X))
    test_pred = np.zeros(len(X_test))
    importance = pd.Series(0.0, index=features)
    skf = StratifiedKFold(n_splits=args.folds, shuffle=True, random_state=args.seed)
    print(f"\nTraining LightGBM, {args.folds} folds, learning rate {args.lr}"
          + (" (+ original data in each training fold)" if orig is not None else ""))
    for fold, (tr, va) in enumerate(skf.split(X, y), 1):
        X_tr, y_tr = X.iloc[tr], y[tr]
        if orig is not None:
            # The original rows go into training only; every fold is scored on competition rows alone.
            X_tr = pd.concat([X_tr, X_orig], ignore_index=True)
            y_tr = np.concatenate([y_tr, y_orig])
        model = lgb.LGBMClassifier(**params)
        model.fit(
            X_tr, y_tr, eval_metric="auc", **eval_kwargs(X.iloc[va], y[va]),
            callbacks=[lgb.early_stopping(200, verbose=False), lgb.log_evaluation(0)],
        )
        oof[va] = model.predict_proba(X.iloc[va])[:, 1]
        test_pred += model.predict_proba(X_test)[:, 1] / args.folds
        importance += pd.Series(model.booster_.feature_importance("gain"), index=features)
        print(f"  fold {fold}: AUC {roc_auc_score(y[va], oof[va]):.5f}, "
              f"best iteration {model.best_iteration_}, {time.time() - t0:.0f}s so far")

    oof_auc = roc_auc_score(y, oof)
    print(f"\nOOF AUC: {oof_auc:.5f}")

    print("\nTop features by gain:")
    imp = (importance / importance.sum()).sort_values(ascending=False)
    for c, v in imp.head(15).items():
        print(f"  {c:<35} {v:.3f}")

    os.makedirs(args.out_dir, exist_ok=True)
    pred_by_id = pd.Series(test_pred, index=test[id_col].to_numpy())
    sub[sub.columns[1]] = sub[id_col].map(pred_by_id)
    if sub[sub.columns[1]].isna().any():
        sys.exit("Some IDs in sample_submission.csv have no prediction; test.csv and the sample don't match.")
    sub_path = os.path.join(args.out_dir, "submission.csv")
    sub.to_csv(sub_path, index=False)
    pd.DataFrame({id_col: train[id_col], target: y, "pred": oof}).to_csv(
        os.path.join(args.out_dir, "oof_lgb.csv"), index=False)
    pd.DataFrame({id_col: test[id_col], "pred": test_pred}).to_csv(
        os.path.join(args.out_dir, "test_lgb.csv"), index=False)
    print(f"\nWrote {sub_path} ({len(sub):,} rows), oof_lgb.csv and test_lgb.csv in {args.out_dir}")
    print(f"Done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
