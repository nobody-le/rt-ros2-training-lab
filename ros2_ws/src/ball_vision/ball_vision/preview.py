from datetime import datetime
from pathlib import Path
from time import monotonic_ns

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_srvs.srv import Trigger
from vision_msgs.msg import Detection2DArray

from .trace import Trace, image_qos, stamp_ns


class Preview(Node):
    def __init__(self):
        super().__init__("preview")
        self.max_age = self.declare_parameter("valid_age_ms", 100.0).value
        self.loss_ns = int(self.declare_parameter("stream_timeout_s", 0.5).value * 1e9)
        self.live = self.declare_parameter("use_live_age", True).value
        self.snapshot_dir = Path(
            self.declare_parameter("snapshot_dir", "runs/snapshots").value
        ).expanduser().resolve()
        trace_dir = self.declare_parameter("trace_dir", "").value
        self.trace = Trace(trace_dir, "preview", ["stamp_ns", "receive_ns", "age_ms", "detections"])
        self.received = 0
        self.valid = 0
        self.detected = 0
        self.last_seen = None
        self.last_stamp = None
        self.state = "WAITING"
        self.create_subscription(Detection2DArray, "/ball/detection", self.receive, 10)
        self.latest_debug_image = None
        self.bridge = CvBridge()
        self.create_service(Trigger, "/preview/save_snapshot", self.save_snapshot)
        if self.declare_parameter("snapshot_input", False).value:
            self.create_subscription(Image, "/ball/debug_image", self.cache_image, image_qos(1))
        self.create_timer(0.025, self.check_timeout)
        self.create_timer(1.0, self.report)

    def announce(self, state):
        if self.state != state:
            self.state = state
            self.get_logger().info(f"STATE {state}")

    def receive(self, msg):
        received_ns = self.get_clock().now().nanoseconds
        self.last_seen = monotonic_ns()
        self.last_stamp = stamp_ns(msg.header)
        age = (received_ns - self.last_stamp) / 1e6 if self.live else None
        self.trace.write(self.last_stamp, received_ns, age, len(msg.detections))
        self.received += 1
        if age is not None and age > self.max_age:
            self.announce("STALE")
            return
        self.valid += 1
        self.detected += int(bool(msg.detections))
        self.announce("DETECTED" if msg.detections else "NO_DETECTION")

    def check_timeout(self):
        if self.last_seen is None:
            return
        if monotonic_ns() - self.last_seen >= self.loss_ns:
            self.announce("STREAM_LOST")
        elif self.live and (self.get_clock().now().nanoseconds - self.last_stamp) / 1e6 > self.max_age:
            self.announce("STALE")

    def report(self):
        self.get_logger().info(
            f"STATS received={self.received} valid={self.valid} detected={self.detected}"
        )

    def cache_image(self, message):
        self.latest_debug_image = message

    def save_snapshot(self, request, response):
        if self.latest_debug_image is None:
            response.success = False
            response.message = "No annotated image received yet"
            return response
        image = self.bridge.imgmsg_to_cv2(self.latest_debug_image, desired_encoding="bgr8")
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        path = self.snapshot_dir / f"snapshot_{datetime.now():%Y%m%d-%H%M%S_%f}.png"
        if not cv2.imwrite(str(path), image):
            response.success = False
            response.message = f"Failed to save {path}"
        else:
            response.success = True
            response.message = f"Saved {path}"
            self.get_logger().info(response.message)
        return response


def main():
    rclpy.init()
    node = Preview()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.trace.close()
        node.destroy_node()
        rclpy.try_shutdown()
