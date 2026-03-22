#!/usr/bin/env bash

CSV="diagnosis_groups.csv"
DATASET_ROOT="$(pwd)"   # run this from inside HBN_BIDS
MOVIE_PATTERN="ses-*/func/*task-movieDM*_bold.nii.gz"

TARGET=35

mkdir -p selected
> selected/diag1.txt
> selected/diag2.txt
> selected/diag3.txt

count1=0
count2=0
count3=0

# Skip header, read CSV
tail -n +2 "$CSV" | while IFS=',' read -r d1 d2 d3; do

  # ---- DIAG 1 ----
  if [[ -n "$d1" && $count1 -lt $TARGET ]]; then
    sid="sub-$d1"
    if ls $sid/$MOVIE_PATTERN >/dev/null 2>&1; then
      echo "$sid" >> selected/diag1.txt
      ((count1++))
    fi
  fi

  # ---- DIAG 2 ----
  if [[ -n "$d2" && $count2 -lt $TARGET ]]; then
    sid="sub-$d2"
    if ls $sid/$MOVIE_PATTERN >/dev/null 2>&1; then
      echo "$sid" >> selected/diag2.txt
      ((count2++))
    fi
  fi

  # ---- DIAG 3 ----
  if [[ -n "$d3" && $count3 -lt $TARGET ]]; then
    sid="sub-$d3"
    if ls $sid/$MOVIE_PATTERN >/dev/null 2>&1; then
      echo "$sid" >> selected/diag3.txt
      ((count3++))
    fi
  fi

  # Stop early if all filled
  if [[ $count1 -ge $TARGET && $count2 -ge $TARGET && $count3 -ge $TARGET ]]; then
    break
  fi

done

# Merge & deduplicate
cat selected/diag1.txt selected/diag2.txt selected/diag3.txt \
| sort -u > selected/keep_subjects.txt

echo "Final counts:"
wc -l selected/diag*.txt
echo "Total kept:"
wc -l selected/keep_subjects.txt

