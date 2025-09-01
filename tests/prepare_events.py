import argparse
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

COLORS = ["red","blue","green","white","black","silver","orange","yellow","gray"]

PLATE_DIGITS = list("0123456789")

def gen_plate(rng: random.Random) -> str:
    # Israeli style 3-2-3 pattern (NNN-NN-NNN)
    nums = [rng.choice(PLATE_DIGITS) for _ in range(8)]
    return f"{nums[0]}{nums[1]}{nums[2]}-{nums[3]}{nums[4]}-{nums[5]}{nums[6]}{nums[7]}"

def gen_location(rng: random.Random):
    # Base around 32.165, 34.807 with small jitter
    lat = 32.165 + rng.uniform(-0.015, 0.015)
    lon = 34.807 + rng.uniform(-0.015, 0.015)
    return {"lat": round(lat, 3), "lon": round(lon, 3)}

def build_event(camera_id: str, event_time: datetime, rng: random.Random, snapshot_seed: int):
    return {
        "camera_id": camera_id,
        "snapshot_path": f"s3://mobility-monitor-snapshots/{camera_id}/snap-{snapshot_seed}.jpg",
        "timestamp": event_time.replace(microsecond=0).isoformat().replace('+00:00','Z'),
        "plate": gen_plate(rng),
        "color": rng.choice(COLORS),
        "location": gen_location(rng)
    }

def main():
    parser = argparse.ArgumentParser(description="Generate partitioned test vehicle events.")
    parser.add_argument('--count', type=int, required=True, help='Total number of events to create')
    parser.add_argument('--out-dir', default='generated_events', help='Root output directory')
    parser.add_argument('--start-time', default=None, help='ISO start time (default: now UTC)')
    parser.add_argument('--cameras', type=int, default=50, help='Number of distinct cameras')
    parser.add_argument('--interval-seconds', type=int, default=1, help='Seconds between generated event timestamps')
    parser.add_argument('--seed', type=int, default=42, help='Deterministic RNG seed')
    args = parser.parse_args()

    rng = random.Random(args.seed)
    root = Path(args.out_dir)
    root.mkdir(parents=True, exist_ok=True)

    if args.start_time:
        start_time = datetime.fromisoformat(args.start_time.replace('Z','+00:00'))
    else:
        start_time = datetime.now(timezone.utc)

    manifest = []
    for i in range(args.count):
        event_time = start_time + timedelta(seconds=i * args.interval_seconds)
        year = event_time.year
        month = f"{event_time.month:02d}"
        day = f"{event_time.day:02d}"
        camera_id = f"cam-{rng.randint(1, args.cameras):02d}"
        event_id = uuid.uuid4().hex
        event = build_event(camera_id, event_time, rng, snapshot_seed=800000 + i)

        rel_dir = Path(f"year={year}/month={month}/day={day}/camera_id={camera_id}")
        full_dir = root / rel_dir
        full_dir.mkdir(parents=True, exist_ok=True)
        file_path = full_dir / f"event-{event_id}.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(event, f, ensure_ascii=False, separators=(',',':'))
        manifest.append(rel_dir.as_posix() + f"/event-{event_id}.json")

    manifest_path = root / 'manifest.txt'
    with open(manifest_path, 'w', encoding='utf-8') as mf:
        mf.write('\n'.join(manifest))

    print(f"Generated {len(manifest)} events under {root}/ in partitioned layout.")
    print(f"Manifest: {manifest_path}")

if __name__ == '__main__':
    main()
