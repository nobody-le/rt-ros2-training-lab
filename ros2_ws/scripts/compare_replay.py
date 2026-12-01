"""Compare the recorded and recomputed Detection2DArray on their shared frame stamps."""
import argparse
from pathlib import Path

import rosbag2_py
from rclpy.serialization import deserialize_message
from vision_msgs.msg import Detection2DArray

from benchmark import saved_raw_stamps

TOPIC = "/ball/detection"


def detections(bag):
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(bag), storage_id="mcap"),
                rosbag2_py.ConverterOptions("", ""))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[TOPIC]))
    results = {}
    while reader.has_next():
        _, payload, _ = reader.read_next()
        msg = deserialize_message(payload, Detection2DArray)
        stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        boxes = [(d.bbox.center.position.x, d.bbox.center.position.y,
                  d.bbox.size_x, d.bbox.size_y) for d in msg.detections]
        results[stamp] = boxes
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("recomputed", type=Path)
    args = parser.parse_args()
    raw = saved_raw_stamps(args.original)
    first, second = detections(args.original), detections(args.recomputed)
    paired = first.keys() & second.keys() & raw
    missing = raw - paired
    presence = [s for s in paired if bool(first[s]) != bool(second[s])]
    counts = [s for s in paired if len(first[s]) != len(second[s])]
    differences = [abs(a - b) for s in paired if len(first[s]) == len(second[s])
                   for x, y in zip(first[s], second[s]) for a, b in zip(x, y)]
    changed = [s for s in paired if len(first[s]) == len(second[s]) and first[s] != second[s]]
    print(f"Recorded raw frames: {len(raw)}")
    print(f"Paired frames: {len(paired)}")
    print(f"Unpaired raw frames: {len(missing)}")
    print(f"Reference results without a replay result: {len(first.keys() - second.keys())}")
    print(f"Replay results without a reference result: {len(second.keys() - first.keys())}")
    print(f"Results without a recorded raw frame: original={len(first.keys() - raw)}, "
          f"replay={len(second.keys() - raw)}")
    print(f"Empty/non-empty mismatches: {len(presence)}")
    print(f"Detection-count mismatches: {len(counts)}")
    print(f"Frames with a changed box: {len(changed)}")
    print(f"Maximum box coordinate/size difference: {max(differences, default=float('nan')):g} px")


if __name__ == "__main__":
    main()
