from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from pathlib import Path


def arg(name, value_type):
    return ParameterValue(LaunchConfiguration(name), value_type=value_type)


def validate_input(context):
    video = context.launch_configurations["video"]
    bag = context.launch_configurations["bag"]
    if bool(video) == bool(bag):
        raise RuntimeError("Pass exactly one input: video:=<file> or bag:=<recorded bag>")
    return []


def generate_launch_description():
    default_config = str(Path(get_package_share_directory("ball_vision")) / "config/debug.yaml")
    args = {
        "video": "", "bag": "", "config": default_config,
        "paused": "false", "loop": "true", "fps": "30.0", "trace_dir": "",
        "subscription_depth": "10", "pending_policy": "inline", "simulated_delay_ms": "0",
        "valid_age_ms": "100.0", "use_live_age": "true",
        "snapshot_input": "false", "review": "false",
    }
    trace_dir = arg("trace_dir", str)
    video_given = IfCondition(PythonExpression(["'", LaunchConfiguration("video"), "' != ''"]))
    bag_given = IfCondition(PythonExpression(["'", LaunchConfiguration("bag"), "' != ''"]))
    return LaunchDescription([
        *[DeclareLaunchArgument(key, default_value=value) for key, value in args.items()],
        OpaqueFunction(function=validate_input),
        Node(package="ball_vision", executable="video_source", output="screen",
             condition=video_given,
             parameters=[{"video": arg("video", str), "fps": arg("fps", float),
                          "paused": arg("paused", bool), "loop": arg("loop", bool),
                          "trace_dir": trace_dir}]),
        ExecuteProcess(cmd=["ros2", "bag", "play", LaunchConfiguration("bag"),
                            "--topics", "/camera/image_raw", "--delay", "2.0"],
                       output="screen", condition=bag_given),
        Node(package="ball_vision", executable="detector", output="screen",
             parameters=[LaunchConfiguration("config"), {
                 "subscription_depth": arg("subscription_depth", int),
                 "pending_policy": arg("pending_policy", str),
                 "simulated_delay_ms": arg("simulated_delay_ms", int),
                 "trace_dir": trace_dir,
             }]),
        Node(package="ball_vision", executable="preview", output="screen",
             parameters=[{"valid_age_ms": arg("valid_age_ms", float),
                          "use_live_age": arg("use_live_age", bool),
                          "trace_dir": trace_dir,
                          "snapshot_input": arg("snapshot_input", bool)}]),
        Node(package="ball_vision", executable="review", output="screen",
             condition=IfCondition(LaunchConfiguration("review"))),
    ])
