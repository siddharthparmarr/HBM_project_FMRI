#!/usr/bin/env python3
import re
import json
from pathlib import Path

import numpy as np
import pandas as pd
import nibabel as nib
from nilearn.glm.first_level import FirstLevelModel
from nilearn.plotting import plot_design_matrix
from nilearn.glm import threshold_stats_img


def parse_time_to_seconds(x):
    """Accepts float/int seconds OR strings like H:MM:SS or M:SS or 0:03:30."""
    if pd.isna(x):
        return np.nan
    if isinstance(x, (int, float, np.integer, np.floating)):
        return float(x)
    s = str(x).strip()
    if not s:
        return np.nan
    # if it's already numeric-as-string
    try:
        return float(s)
    except ValueError:
        pass

    # handle H:MM:SS, M:SS, 0:MM:SS
    parts = s.split(":")
    if len(parts) == 2:
        m, sec = parts
        return float(m) * 60.0 + float(sec)
    if len(parts) == 3:
        h, m, sec = parts
        return float(h) * 3600.0 + float(m) * 60.0 + float(sec)

    raise ValueError(f"Unrecognized time format: {x!r}")


def safe_label(s: str) -> str:
    s = s.strip()
    s = s.replace("&", "and")
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"[^A-Za-z0-9_\-]+", "", s)  # drop commas, etc.
    return s


def detect_tr(bold_nii: Path, bold_json: Path | None):
    # Prefer JSON if present
    if bold_json and bold_json.exists():
        with open(bold_json, "r") as f:
            meta = json.load(f)
        tr = meta.get("RepetitionTime", None)
        if tr:
            return float(tr)

    # Fallback to NIfTI header
    img = nib.load(str(bold_nii))
    tr = float(img.header.get_zooms()[3])
    return tr


def load_events(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)

    # normalize columns
    df = df.rename(columns={
        "ev": "trial_type",
        "parametric modulation": "modulation",
        "parametric_modulation": "modulation",
    })

    if "trial_type" not in df.columns:
        raise RuntimeError(f"events CSV missing 'ev' column (trial_type). Columns={list(df.columns)}")
    if "onset" not in df.columns or "duration" not in df.columns:
        raise RuntimeError(f"events CSV must have onset + duration. Columns={list(df.columns)}")

    df["trial_type"] = df["trial_type"].astype(str).str.strip()
    df["onset"] = df["onset"].apply(parse_time_to_seconds)
    df["duration"] = df["duration"].apply(parse_time_to_seconds)

    if "modulation" in df.columns:
        df["modulation"] = pd.to_numeric(df["modulation"], errors="coerce").fillna(1.0)
    else:
        df["modulation"] = 1.0

    # drop invalid
    df = df.dropna(subset=["trial_type", "onset", "duration"])
    df = df[df["duration"] > 0]
    df = df.sort_values("onset").reset_index(drop=True)

    return df[["onset", "duration", "trial_type", "modulation"]]


def select_confounds(conf_tsv: Path) -> pd.DataFrame:
    conf = pd.read_csv(conf_tsv, sep="\t")

    # A solid “basic” set similar to typical fMRIPrep usage
    wanted = [
        # motion
        "trans_x", "trans_y", "trans_z", "rot_x", "rot_y", "rot_z",
        "trans_x_derivative1", "trans_y_derivative1", "trans_z_derivative1",
        "rot_x_derivative1", "rot_y_derivative1", "rot_z_derivative1",
        "trans_x_power2", "trans_y_power2", "trans_z_power2",
        "rot_x_power2", "rot_y_power2", "rot_z_power2",
        "trans_x_derivative1_power2", "trans_y_derivative1_power2", "trans_z_derivative1_power2",
        "rot_x_derivative1_power2", "rot_y_derivative1_power2", "rot_z_derivative1_power2",

        # tissue signals
        "csf", "white_matter",

        # global (optional but common)
        "global_signal",
    ]

    keep = [c for c in wanted if c in conf.columns]

    # Add a few aCompCor components if present
    acomp = [c for c in conf.columns if c.startswith("a_comp_cor_")]
    keep += acomp[:5]  # first 5 is usually enough

    if not keep:
        raise RuntimeError(f"No expected confounds found in {conf_tsv}")

    X = conf[keep].copy()

    # Make numeric and handle NaNs
    for c in X.columns:
        X[c] = pd.to_numeric(X[c], errors="coerce")

    # fill NaNs with column median then 0
    X = X.apply(lambda col: col.fillna(col.median()), axis=0).fillna(0.0)

    return X


def main():
    # --- EDIT THESE 2 LINES ONLY ---
    SUB = "sub-NDARAC904DMU"
    EVENTS_CSV = Path("/home/vivi/Downloads/hbm_data/processed_hbm/HBM_EVs - Sheet1.csv")
    # -------------------------------

    deriv = Path(".").resolve()
    outdir = deriv / "glm_out" / SUB
    outdir.mkdir(parents=True, exist_ok=True)

    # Find inputs (fMRIPrep-like)
    bold = "/home/vivi/Downloads/hbm_data/processed_hbm/sub-NDARAC904DMU_ses-HBNsiteRU_task-movieDM_space-MNI152NLin2009cAsym_res-2_desc-preproc_bold.nii.gz"
    conf = "/home/vivi/Downloads/hbm_data/code/sub-NDARAC904DMU_ses-HBNsiteRU_task-movieDM_desc-confounds_timeseries.tsv"
    #bold_json = bold.with_suffix(".json") if bold.with_suffix(".json").exists() else None

    tr = 0.8
    print(f"Using TR (t_r) = {tr}")

    events = load_events(EVENTS_CSV)
    # normalize trial labels a bit (optional): title-case, fix duplicates like "cute" vs "Cute"
    events["trial_type"] = events["trial_type"].str.strip()
    events["trial_type"] = events["trial_type"].replace({"cute": "Cute"})

    confounds = select_confounds(conf)

    # Save what we used
    events.to_csv(outdir / "movieDM_events.tsv", sep="\t", index=False)
    confounds.to_csv(outdir / "confounds_used.tsv", sep="\t", index=False)

    model = FirstLevelModel(
        t_r=tr,
        slice_time_ref=0.0,
        hrf_model="spm",
        drift_model="cosine",
        high_pass=0.01,       # common default
        noise_model="ar1",
        standardize=False,
        signal_scaling=0,     # leave as-is
        minimize_memory=True,
    )

    model = model.fit(str(bold), events=events, confounds=confounds)

    # Design matrix
    dm = model.design_matrices_[0]
    dm.to_csv(outdir / "design_matrix.tsv", sep="\t", index=False)
    fig = plot_design_matrix(dm)
    fig.figure.savefig(outdir / "design_matrix.png", dpi=150, bbox_inches="tight")

    # Contrasts: each condition vs implicit baseline
    conds = sorted(events["trial_type"].unique().tolist())
    (outdir / "contrasts.txt").write_text("\n".join(conds) + "\n")
    print(conds)
    for c in conds:
        if c == "Funny":
            contrast = f"{c} - Neutral"

            z = model.compute_contrast(contrast, output_type="z_score")
            b = model.compute_contrast(contrast, output_type="effect_size")

            # Apply Z threshold
            z_thresh, thr = threshold_stats_img(
                z,
                threshold=2.3,
                height_control=None
            )

            z.to_filename(outdir / f"z_{safe_label(c)}.nii.gz")
            z_thresh.to_filename(outdir / f"z_{safe_label(c)}_thr2p3.nii.gz")

            b.to_filename(outdir / f"beta_{safe_label(c)}.nii.gz")

    print("Done. Wrote:", outdir)
if __name__ == "__main__":
    main()
