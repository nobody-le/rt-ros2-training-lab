# ROS 2 基础练习

配合 RT 视觉组 《ROS 2 基础》 使用。四题共用一个工作空间，各自从下列起点复跑。实验产物放在 `runs/`，提交的配置、代码和验收摘要按题号整理。

## 从干净工作空间开始

使用 WSL Ubuntu 24.04、ROS 2 Jazzy 和系统 Python。先退出上一课的 Python 虚拟环境。在个人 Fork 中建立工作分支，以下命令均从仓库根目录开始。

```bash
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths ros2_ws/src --ignore-src -r -y
cd ros2_ws
colcon build --symlink-install
cd ..
source ros2_ws/install/setup.bash

ros2 launch ball_vision ball_pipeline.launch.py video:="$PWD/assets/clip_a.mp4"
```

缺少工具时可用 APT 安装 `python3-rosdep` 和 `python3-colcon-common-extensions`。首次使用 rosdep 时先运行 `sudo rosdep init`，再运行 `rosdep update --rosdistro jazzy`。图形巡检可用 `ros-jazzy-rqt-graph` 和 `ros-jazzy-rqt-image-view`。每个新终端先加载本工作空间的 `install/setup.bash`。如果与别的实验互相发现，给本实验所有终端使用相同、独立的 `ROS_DOMAIN_ID`，结束一题后停止本题节点再开下一题。

## 任务一　替换视觉链路的输入源

同一套检测与预览节点接受两种输入，用 `video:=` 或 `bag:=` 二选一；两者同时给出或不给出都会启动失败。两种模式只有 `/camera/image_raw` 的发布者不同。

### 视频输入

```bash
ros2 launch ball_vision ball_pipeline.launch.py video:="$PWD/assets/clip_a.mp4"
```

`video_source` 用 OpenCV 逐帧读取视频，按 `fps` 定时发布，消息时间戳取发布时的节点时钟。

### 参考录包输入

启动录包接收端，先把 `/ball/detection` 写成新的 MCAP：

```bash
ros2 bag record -s mcap -o runs/task01_replay/bag /ball/detection
```

另开一个终端启动同一链路。`bag:=` 会执行 `ros2 bag play <录包> --topics /camera/image_raw`，只回放原图，保留录包中的历史时间戳；`use_live_age:=false` 关闭预览的实时年龄判定：

```bash
ros2 launch ball_vision ball_pipeline.launch.py bag:="$PWD/assets/reference_bag" use_live_age:=false
```

看到 `All messages played` 后，在录制终端按 Ctrl-C 完成落盘，再停止链路。回放结果在新录包的 `/ball/detection` 中，参考录包里的原检测结果没有被回放。

```bash
python3 ros2_ws/scripts/compare_replay.py assets/reference_bag runs/task01_replay/bag
```

### 共用接口与时间戳

| 话题 | 消息类型 | 视频模式发布者 | 录包模式发布者 | 时间戳约定 |
| --- | --- | --- | --- | --- |
| `/camera/image_raw` | `sensor_msgs/msg/Image`，`bgr8`，416×300，`camera_optical_frame` | `video_source` | `ros2 bag play` | 视频模式为发布时的节点时钟；录包模式为录包中保存的历史时间戳 |
| `/ball/detection` | `vision_msgs/msg/Detection2DArray` | `detector` | `detector` | 原样复制对应原图消息的 `header.stamp` 和 `header.frame_id` |

检测器以 Best Effort、深度 10 订阅 `/camera/image_raw`，每个输入帧恰好产生一条 `/ball/detection`；无球时 `detections` 为空。配对只看消息头时间戳，精确到纳秒，与录包接收时间无关。视频模式时间戳连续递增；录包模式沿用固定历史时间戳，因此预览必须关闭实时年龄判定。

片段 A 的验收帧如下，帧号从 0 开始：

| 帧 | `header.stamp` (ns) | 参考/回放检测数 | 画面与消息 |
| --- | --- | --- | --- |
| 80（可见） | 1700000002666666666 | 1 / 1 | [frame_080.png](submission/task01/frames/frame_080.png) |
| 94（完全出画） | 1700000003133333333 | 0 / 0 | [frame_094.png](submission/task01/frames/frame_094.png) |
| 104（重新入画） | 1700000003466666666 | 1 / 1 | [frame_104.png](submission/task01/frames/frame_104.png) |

本次回放与参考录包按时间戳配对：116 帧全部配对成功，未配对 0 帧，空/非空、检测数量和框坐标均无差异（最大坐标差 0 px）。完整输出见 [comparison.txt](submission/task01/comparison.txt)，三帧画面和消息见 [acceptance_frames.json](submission/task01/acceptance_frames.json)。[pipeline.png](submission/task01/pipeline.png) 标出两种模式各自的原图发布者。

重新生成三帧证据：

```bash
python3 ros2_ws/scripts/replay_evidence.py assets/reference_bag runs/task01_replay/bag submission/task01
```

## 任务二　参数配置错误的检测与诊断

基线阈值为 `minimum_fill: 0.58`，使用包内 `config/debug.yaml`。从以下入口加载指定文件：

```bash
ros2 launch ball_vision ball_pipeline.launch.py video:="$PWD/assets/clip_a.mp4" config:="$PWD/cases/params/explicit_default.yaml"
```

`cases/params/` 提供显式合法值、节点名错配、类型错误三份验收输入。比赛与调试配置的区分、校验与入口由你实现。运行时验证用片段 A 第 80 帧，把调试阈值从 `0.58` 改成浮点数 `1.0`，核对改动前后该帧的检测行为。

## 任务三　保存训练快照与复查录像

启动时暂停供图，可先验证没有图像的情况。预览节点已接好标注图像缓存，预期服务为 `/preview/save_snapshot`，类型为 `std_srvs/srv/Trigger`。

```bash
ros2 launch ball_vision ball_pipeline.launch.py video:="$PWD/assets/clip_a.mp4" paused:=true snapshot_input:=true review:=true
```

需要生成画面时将 `/video_source` 的 `paused` 改为 `false`。快照放在 `runs/snapshots/`，成功应答应报告保存路径。动作的两个起始用例：

```bash
ros2 run ball_vision review_client "$PWD/assets/reference_bag" --start-frame 75 --frame-count 30
ros2 run ball_vision review_client "$PWD/assets/reference_bag" --start-frame 15 --frame-count 90 --cancel-after 0.5
```

动作帧号从 0 开始。两次终态分别应为 `SUCCEEDED` 和 `CANCELED`，取消时的统计只覆盖已经处理的帧。

## 任务四　验证预览实时性与复盘完整性

运行基线前停止其他视觉链路。基线为图像订阅深度 1、Best Effort，节点内部按到达顺序保留最多 10 个待处理帧。输入为 30 FPS，实际处理不足 50 ms 时补足到 50 ms。

```bash
python3 ros2_ws/scripts/benchmark.py assets/clip_a.mp4 runs/task04_a_fifo --policy fifo --valid-age-ms 100
```

工具等待录包发现原图和检测两个话题后才启动供图。每次运行用一个新目录。选用最新待处理帧方案时，补齐节点内部策略，并用同一工具的 `--policy latest` 测量。两组的输入、负载、QoS 和有效期限一致。片段 B 复验沿用在 A 上选定的设置，按题面保留失败结果。

`summary.csv` 汇总源端发布、处理、跳过、有效结果、年龄 P95、原图入包和缺录数量。`missing_raw.csv` 列出具体缺录源帧；`launch.log` 留有实际队列设置与预览状态。帧龄 P95 仅按预览收到的结果计算。暂停恢复用循环播放的链路单独观察，暂停两个实时时钟秒，并核对 `STALE`、`STREAM_LOST` 和新结果恢复。

## 素材与提交

[素材说明与来源](assets/README.md)列出两段输入、验收帧和录包构成。不要提交 `build/`、`install/`、`log/` 或运行时生成的录包。可用 [测量记录表](submission/task04-metrics.csv)填写 A 的两组和 B 的复验。修改个人 README，列出你提交的四题入口和复跑参数。

节点框架源于 RT 视觉组 [篮球检测 ROS 2 示范](https://github.com/Ecrypted-Data/rt-basketball-output-lab/tree/bf48abf5de2e0d5f32d2bb0fd86c30b7080580d9/ros2_ws)。本仓库使用另两段录像和相应的起始配置。
