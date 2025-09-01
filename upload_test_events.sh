#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 2 ]; then
  echo "Usage: $0 <rate_per_second> <duration_seconds> [bucket]" >&2
  exit 1
fi
RATE=$1
DURATION=$2
BUCKET=${3:-mobility-monitor-raw-events}
OUT_DIR=${OUT_DIR:-generated_events}
CAMERAS=${CAMERAS:-50}
SEED=${SEED:-42}
PREFIX=${PREFIX:-}   # optional key prefix inside bucket

TOTAL=$(( RATE * DURATION ))

echo "Generating $TOTAL events (rate=$RATE/s duration=$DURATION s)"
python prepare_events.py --count "$TOTAL" --out-dir "$OUT_DIR" --cameras "$CAMERAS" --seed "$SEED"

echo "Collecting files..."
mapfile -t FILES < <(find "$OUT_DIR" -type f -name '*.json' | sort)
COUNT=${#FILES[@]}
if [ "$COUNT" -lt "$TOTAL" ]; then
  echo "Error: only $COUNT files found, expected $TOTAL" >&2
  exit 1
fi

echo "Starting timed uploads..."
START_TS=$(date +%s)
for (( sec=0; sec<DURATION; sec++ )); do
  WINDOW_START=$(date +%s%3N)
  OFFSET=$(( sec * RATE ))
  FAIL=0
  for (( i=0; i<RATE; i++ )); do
    IDX=$(( OFFSET + i ))
    FILE="${FILES[$IDX]}"
    REL="${FILE#$OUT_DIR/}"
    # Validate expected pattern
    if [[ ! $REL =~ ^year=[0-9]{4}/month=[0-9]{2}/day=[0-9]{2}/camera_id=cam-[0-9]{2}/event-[0-9a-f]{32}\.json$ ]]; then
      echo "WARN: skipping unexpected path: $REL" >&2
      continue
    fi
    if [[ -n "$PREFIX" ]]; then
      KEY="$PREFIX/$REL"
    else
      KEY="$REL"
    fi
    if ! aws s3 cp "$FILE" "s3://$BUCKET/$KEY" --content-type application/json >/dev/null 2>&1; then
      echo "WARN: upload failed: $REL" >&2
      FAIL=$((FAIL+1))
    fi &
  done
  wait
  WINDOW_END=$(date +%s%3N)
  ELAPSED=$(( WINDOW_END - WINDOW_START ))
  if [ $sec -lt $(( DURATION - 1 )) ]; then
    SLEEP_MS=$(( 1000 - ELAPSED ))
    if [ $SLEEP_MS -gt 0 ]; then
      sleep $(awk -v ms=$SLEEP_MS 'BEGIN{printf "%.3f", ms/1000}')
    fi
  fi
  UPLOADED=$(( (sec + 1) * RATE ))
  echo "[$((sec+1))/${DURATION}s] Uploaded ${UPLOADED}/${TOTAL} events (failures this second: $FAIL)"
done
TOTAL_TIME=$(( $(date +%s) - START_TS ))
echo "Done. Uploaded $TOTAL events in ${TOTAL_TIME}s"
