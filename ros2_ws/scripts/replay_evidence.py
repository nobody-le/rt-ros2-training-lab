"""Render acceptance frames from a replay and print their paired detection messages."""
import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import Image
from vision_msgs.msg import Detection2DArray

IMAGE_TOPIC = "/camera/image_raw"
DETECTION_TOPIC = "/ball/detection"


def stamp_ns(header):
    return header.stamp.sec * 1_000_000_000 + header.stamp.nanosec


def read_images(bag):
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(bag), storage_id="mcap"),
                rosbag2_py.ConverterOptions("", ""))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[IMAGE_TOPIC]))
    images = {}
    while reader.has_next():
        _, payload, _ = reader.read_next()
        message = deserialize_message(payload, Image)
        images[stamp_ns(message.header)] = message
    return images


def read_detections(bag):
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(bag), storage_id="mcap"),
                rosbag2_py.ConverterOptions("", ""))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[DETECTION_TOPIC]))
    results = {}
    while reader.has_next():
        _, payload, _ = reader.read_next()
        message = deserialize_message(payload, Detection2DArray)
        results[stamp_ns(message.header)] = [
            {"center_x": detection.bbox.center.position.x,
             "center_y": detection.bbox.center.position.y,
             "size_x": detection.bbox.size_x,
             "size_y": detection.bbox.size_y}
            for detection in message.detections
        ]
    return results


def read_frame_stamps(path):
    with path.open(newline="") as source:
        return {int(row["frame"]): int(row["stamp_ns"]) for row in csv.DictReader(source)}


def annotated_image(message, frame, stamp, detections):
    image = np.frombuffer(message.data, dtype=np.uint8).reshape(message.height, message.width, -1)
    image = image.copy()
    if message.encoding == "rgb8":
        image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    lines = [f"frame {frame}", f"stamp {stamp}", f"detections {len(detections)}"]
    for index, line in enumerate(lines):
        position = (8, 24 + 22 * index)
        cv2.putText(image, line, position, cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(image, line, position, cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    for detection in detections:
        center = (round(detection["center_x"]), round(detection["center_y"]))
        cv2.circle(image, center, round(detection["size_x"] / 2), (40, 255, 40), 3)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_bag", type=Path)
    parser.add_argument("replay_bag", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames-csv", type=Path,
                        help="Defaults to reference_frames.csv next to the reference bag.")
    parser.add_argument("--frames", type=int, nargs="+", default=[80, 94, 104])
    args = parser.parse_args()

    frames_csv = args.frames_csv or args.reference_bag.parent / "reference_frames.csv"
    frame_stamps = read_frame_stamps(frames_csv)
    images = read_images(args.reference_bag)
    reference = read_detections(args.reference_bag)
    replay = read_detections(args.replay_bag)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "frames").mkdir(exist_ok=True)

    records = []
    for frame in args.frames:
        stamp = frame_stamps.get(frame)
        if stamp is None:
            raise SystemExit(f"Frame {frame} is missing from {frames_csv}")
        if stamp not in images:
            raise SystemExit(f"Frame {frame}: no raw image at stamp {stamp} in {args.reference_bag}")
        if stamp not in replay:
            raise SystemExit(f"Frame {frame}: no replay detection at stamp {stamp} in {args.replay_bag}")
        detections = replay[stamp]
        image = annotated_image(images[stamp], frame, stamp, detections)
        name = f"frames/frame_{frame:03d}.png"
        if not cv2.imwrite(str(args.output / name), image):
            raise SystemExit(f"Could not write {args.output / name}")
        records.append({
            "frame": frame,
            "stamp_ns": stamp,
            "frame_id": images[stamp].header.frame_id,
            "image": name,
            "reference": {"count": len(reference.get(stamp, [])),
                          "detections": reference.get(stamp, [])},
            "replay": {"count": len(detections), "detections": detections},
        })
        print(f"frame {frame} stamp {stamp} reference={len(reference.get(stamp, []))} "
              f"replay={len(detections)} image={name}")

    with (args.output / "acceptance_frames.json").open("w") as output:
        json.dump({"frames": records}, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
