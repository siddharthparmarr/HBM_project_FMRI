#!/usr/bin/env bash
set -e

echo "Step 1: Cloning HBN_BIDS"
if [ ! -d HBN_BIDS ]; then
  datalad clone https://github.com/ReproBrainChart/HBN_BIDS.git
fi

cd HBN_BIDS

echo "Step 2: Selecting 35+35+35 subjects with movieDM"

CSV="diagnosis_groups.csv"
DATASET_ROOT="$(pwd)"
MOVIE_PATTERN="ses-*/func/*task-movieDM*_bold.nii.gz"
TARGET=35

mkdir -p selected
> selected/diag1.txt
> selected/diag2.txt
> selected/diag3.txt

count1=0
count2=0
count3=0

tail -n +2 "../$CSV" | while IFS=',' read -r d1 d2 d3; do

  if [[ -n "$d1" && $count1 -lt $TARGET ]]; then
    sid="sub-$d1"
    if ls $sid/$MOVIE_PATTERN >/dev/null 2>&1; then
      echo "$sid" >> selected/diag1.txt
      ((count1++))
    fi
  fi

  if [[ -n "$d2" && $count2 -lt $TARGET ]]; then
    sid="sub-$d2"
    if ls $sid/$MOVIE_PATTERN >/dev/null 2>&1; then
      echo "$sid" >> selected/diag2.txt
      ((count2++))
    fi
  fi

  if [[ -n "$d3" && $count3 -lt $TARGET ]]; then
    sid="sub-$d3"
    if ls $sid/$MOVIE_PATTERN >/dev/null 2>&1; then
      echo "$sid" >> selected/diag3.txt
      ((count3++))
    fi
  fi

  if [[ $count1 -ge $TARGET && $count2 -ge $TARGET && $count3 -ge $TARGET ]]; then
    break
  fi

done

cat selected/diag1.txt selected/diag2.txt selected/diag3.txt \
| sort -u > selected/keep_subjects.txt

echo "Final counts:"
wc -l selected/diag*.txt
echo "Total kept:"
wc -l selected/keep_subjects.txt

echo "Step 3: Downloading movieDM functional data"

while read s; do
  datalad get -r \
    $s/ses-*/func/*task-movieDM*_bold.nii.gz \
    $s/ses-*/func/*task-movieDM*_bold.json \
    $s/ses-*/func/*task-movieDM*_events.tsv
done < selected/keep_subjects.txt

echo "Step 4: Downloading T1w anatomical data"

while read s; do
  datalad get -r \
    $s/ses-*/anat/*T1w*.nii.gz \
    $s/ses-*/anat/*T1w*.json
done < selected/keep_subjects.txt

echo "Step 5: Downloading T2w anatomical data"

while read s; do
  datalad get -r \
    $s/ses-*/anat/*T2w*.nii.gz \
    $s/ses-*/anat/*T2w*.json
done < selected/keep_subjects.txt


cd ..

echo "Step 7: Creating HBN_movieDM_105 dataset"

mkdir -p HBN_movieDM_105

while read s; do
  rsync -a HBN_BIDS/$s HBN_movieDM_105/
done < HBN_BIDS/selected/keep_subjects.txt

echo " DONE: HBN_movieDM_105 prepared (movieDM + anat + fmap)"

