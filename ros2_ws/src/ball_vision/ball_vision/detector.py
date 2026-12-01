from queue import Empty, Full, Queue
from threading import Event, Thread
from time import perf_counter, sleep

import cv2
import rclpy
from cv_bridge import CvBridge
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from sensor_msgs.msg import Image
from vision_msgs.msg import Detection2D, Detection2DArray

from .detection import detect_ball
from .trace import Trace, image_qos, stamp_ns


class Detector(Node):
    def __init__(self):
        super().__init__("detector")
        depth = self.declare_parameter("subscription_depth", 10).value
        self.policy = self.declare_parameter("pending_policy", "inline").value
        self.delay = self.declare_parameter("simulated_delay_ms", 0).value / 1000
        trace_dir = self.declare_parameter("trace_dir", "").value
        self.declare_parameters("", [
            ("hsv_low", [0, 65, 45]),
            ("hsv_high", [16, 255, 255]),
            ("minimum_fill", 0.58),
            ("minimum_radius", 7.0),
            ("maximum_radius_fraction", 0.13),
        ])
        defaults = {p.name: p.value for p in self.get_parameters([
            "hsv_low", "hsv_high", "minimum_fill", "minimum_radius", "maximum_radius_fraction",
        ])}
        if self.policy not in ("inline", "fifo", "latest") or depth < 1:
            raise ValueError("Expected a positive subscription depth and inline, fifo or latest.")
        self.get_logger().info(f"Effective minimum_fill={defaults['minimum_fill']}")
        self.thresholds = defaults
        self.add_on_set_parameters_callback(self.validate)
        self.add_post_set_parameters_callback(self.load_thresholds)
        self.bridge = CvBridge()
        self.trace = Trace(trace_dir, "detector", ["stamp_ns", "enqueue_ns", "start_ns", "output_ns"])
        self.output = self.create_publisher(Detection2DArray, "/ball/detection", 10)
        self.debug = self.create_publisher(Image, "/ball/debug_image", image_qos(1))
        self.stop = Event()
        self.worker = None
        if self.policy != "inline":
            # fifo keeps a bounded backlog; latest keeps one slot that every new frame replaces.
            self.pending = Queue(maxsize=1 if self.policy == "latest" else 10)
            self.worker = Thread(target=self.drain, name="detection-worker", daemon=True)
            self.worker.start()
        self.create_subscription(Image, "/camera/image_raw", self.receive, image_qos(depth))
        self.get_logger().info(f"subscription_depth={depth} pending_policy={self.policy}")

    def validate(self, parameters):
        proposed = self.thresholds | {p.name: p.value for p in parameters if p.name in self.thresholds}
        low, high = proposed["hsv_low"], proposed["hsv_high"]
        if len(low) != 3 or len(high) != 3:
            return SetParametersResult(successful=False, reason="HSV limits each need 3 values")
        if any(not 0 <= lo <= hi <= limit for lo, hi, limit in zip(low, high, (179, 255, 255))):
            return SetParametersResult(successful=False, reason="Invalid HSV bounds")
        if not (0 <= proposed["minimum_fill"] <= 1 and proposed["minimum_radius"] > 0
                and 0 < proposed["maximum_radius_fraction"] <= 1):
            return SetParametersResult(successful=False, reason="Invalid circle thresholds")
        return SetParametersResult(successful=True)

    def load_thresholds(self, parameters):
        self.thresholds = self.thresholds | {p.name: p.value for p in parameters if p.name in self.thresholds}

    def receive(self, msg):
        queued_ns = self.get_clock().now().nanoseconds
        if self.policy == "inline":
            self.process(msg, queued_ns)
            return
        try:
            self.pending.put_nowait((msg, queued_ns))
        except Full:
            try:
                self.pending.get_nowait()
            except Empty:
                pass
            self.pending.put_nowait((msg, queued_ns))

    def drain(self):
        while not self.stop.is_set():
            try:
                msg, queued_ns = self.pending.get(timeout=0.1)
            except Empty:
                continue
            self.process(msg, queued_ns)

    def process(self, msg, queued_ns):
        start_ns = self.get_clock().now().nanoseconds
        started = perf_counter()
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        ball = detect_ball(frame, **self.thresholds)
        output = Detection2DArray()
        output.header = msg.header
        if ball is not None:
            det = Detection2D()
            det.header = msg.header
            det.bbox.center.position.x = float(ball.x)
            det.bbox.center.position.y = float(ball.y)
            det.bbox.size_x = float(2 * ball.radius)
            det.bbox.size_y = float(2 * ball.radius)
            output.detections.append(det)
        if self.debug.get_subscription_count():
            marked = frame.copy()
            if ball is not None:
                cv2.circle(marked, (ball.x, ball.y), ball.radius, (40, 255, 40), 4)
            debug_msg = self.bridge.cv2_to_imgmsg(marked, encoding="bgr8")
            debug_msg.header = msg.header
            self.debug.publish(debug_msg)
        remaining = self.delay - (perf_counter() - started)
        if remaining > 0:
            sleep(remaining)
        self.output.publish(output)
        self.trace.write(stamp_ns(msg.header), queued_ns, start_ns, self.get_clock().now().nanoseconds)

    def close(self):
        self.stop.set()
        if self.worker is not None:
            self.worker.join()
        self.trace.close()


def main():
    rclpy.init()
    node = Detector()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.close()
        node.destroy_node()
        rclpy.try_shutdown()
