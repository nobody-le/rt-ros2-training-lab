import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, LogInfo, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from pathlib import Path

DETECTOR_PARAMETERS = {
    "hsv_low", "hsv_high", "minimum_fill", "minimum_radius", "maximum_radius_fraction",
}


def arg(name, value_type):
    return ParameterValue(LaunchConfiguration(name), value_type=value_type)


def invalid(path, reason):
    raise RuntimeError(f"Invalid detector config {path}: {reason}")


def validate_detector_config(path, mode):
    try:
        data = yaml.safe_load(path.read_text())
    except (OSError, UnicodeDecodeError) as error:
        invalid(path, error)
    except yaml.YAMLError as error:
        invalid(path, f"YAML error: {error}")
    if not isinstance(data, dict) or "detector" not in data:
        found = sorted(data) if isinstance(data, dict) else type(data).__name__
        invalid(path, f"expected top-level node 'detector', found {found}")
    extra = sorted(set(data) - {"detector"})
    if extra:
        invalid(path, f"unexpected top-level node(s) {extra}")
    node = data["detector"]
    if not isinstance(node, dict) or not isinstance(node.get("ros__parameters"), dict):
        invalid(path, "detector must contain a ros__parameters mapping")
    parameters = node["ros__parameters"]
    unknown = sorted(set(parameters) - DETECTOR_PARAMETERS)
    if unknown:
        invalid(path, f"unknown detector parameter(s) {unknown}")
    if "minimum_fill" in parameters:
        value = parameters["minimum_fill"]
        if isinstance(value, bool) or not isinstance(value, float):
            invalid(path, f"minimum_fill must be a float, got {type(value).__name__} ({value!r})")
        if not 0 <= value <= 1:
            invalid(path, f"minimum_fill must be within [0, 1], got {value}")
    for name, limit in (("hsv_low", 179), ("hsv_high", 255)):
        if name not in parameters:
            continue
        value = parameters[name]
        if (not isinstance(value, list) or len(value) != 3
                or any(isinstance(item, bool) or not isinstance(item, int) for item in value)):
            invalid(path, f"{name} must be a list of three integers")
        if any(not 0 <= item <= limit for item in value):
            invalid(path, f"{name} values must be within [0, {limit}]")
    if "hsv_low" in parameters and "hsv_high" in parameters:
        if any(low > high for low, high in zip(parameters["hsv_low"], parameters["hsv_high"])):
            invalid(path, "hsv_low must not exceed hsv_high")
    for name in ("minimum_radius", "maximum_radius_fraction"):
        if name not in parameters:
            continue
        value = parameters[name]
        if isinstance(value, bool) or not isinstance(value, float):
            invalid(path, f"{name} must be a float, got {type(value).__name__} ({value!r})")
        if name == "minimum_radius" and value <= 0:
            invalid(path, f"minimum_radius must be positive, got {value}")
        if name == "maximum_radius_fraction" and not 0 < value <= 1:
            invalid(path, f"maximum_radius_fraction must be within (0, 1], got {value}")
    if mode == "competition":
        missing = sorted(DETECTOR_PARAMETERS - set(parameters))
        if missing:
            invalid(path, f"competition config is missing {missing}")


def validate_input(context):
    video = context.launch_configurations["video"]
    bag = context.launch_configurations["bag"]
    if bool(video) == bool(bag):
        raise RuntimeError("Pass exactly one input: video:=<file> or bag:=<recorded bag>")
    return []


def detector_node(context):
    mode = context.launch_configurations["mode"].strip()
    config = context.launch_configurations["config"].strip()
    if mode not in ("debug", "competition"):
        raise RuntimeError(f"mode must be debug or competition, got {mode!r}")
    if not config:
        if mode == "competition":
            raise RuntimeError("Competition mode requires config:=<validated YAML>")
        config = str(Path(get_package_share_directory("ball_vision")) / "config/debug.yaml")
    path = Path(config).expanduser().resolve()
    validate_detector_config(path, mode)
    return [
        LogInfo(msg=f"Detector config mode={mode} path={path}"),
        Node(package="ball_vision", executable="detector", output="screen",
             parameters=[str(path), {
                 "subscription_depth": arg("subscription_depth", int),
                 "pending_policy": arg("pending_policy", str),
                 "simulated_delay_ms": arg("simulated_delay_ms", int),
                 "trace_dir": arg("trace_dir", str),
             }]),
    ]


def generate_launch_description():
    args = {
        "video": "", "bag": "", "mode": "debug", "config": "",
        "paused": "false", "loop": "true", "fps": "30.0", "trace_dir": "",
        "subscription_depth": "10", "pending_policy": "inline", "simulated_delay_ms": "0",
        "valid_age_ms": "100.0", "use_live_age": "true",
        "snapshot_input": "false", "snapshot_dir": "runs/snapshots", "review": "false",
    }
    trace_dir = arg("trace_dir", str)
    video_given = IfCondition(PythonExpression(["'", LaunchConfiguration("video"), "' != ''"]))
    bag_given = IfCondition(PythonExpression(["'", LaunchConfiguration("bag"), "' != ''"]))
    return LaunchDescription([
        *[DeclareLaunchArgument(key, default_value=value) for key, value in args.items()],
        OpaqueFunction(function=validate_input),
        OpaqueFunction(function=detector_node),
        Node(package="ball_vision", executable="video_source", output="screen",
             condition=video_given,
             parameters=[{"video": arg("video", str), "fps": arg("fps", float),
                          "paused": arg("paused", bool), "loop": arg("loop", bool),
                          "trace_dir": trace_dir}]),
        ExecuteProcess(cmd=["ros2", "bag", "play", LaunchConfiguration("bag"),
                            "--topics", "/camera/image_raw", "--delay", "2.0"],
                       output="screen", condition=bag_given),
        Node(package="ball_vision", executable="preview", output="screen",
             parameters=[{"valid_age_ms": arg("valid_age_ms", float),
                          "use_live_age": arg("use_live_age", bool),
                          "trace_dir": trace_dir,
                          "snapshot_input": arg("snapshot_input", bool),
                          "snapshot_dir": arg("snapshot_dir", str)}]),
        Node(package="ball_vision", executable="review", output="screen",
             condition=IfCondition(LaunchConfiguration("review"))),
    ])
