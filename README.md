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

`minimum_fill` 有两份配置：

| 文件 | 用途 | 值 | 入口 |
| --- | --- | ---: | --- |
| `config/debug.yaml` | 调试基线，可省略 `config:=` 使用 | 0.58 | `mode:=debug` |
| `config/competition.yaml` | 比赛冻结配置 | 0.58 | `mode:=competition` + `config:=` |

启动时先校验配置，再创建检测节点。顶层节点必须是 `detector`，参数名必须已知，`minimum_fill` 必须是 `[0, 1]` 内的浮点数；比赛配置还必须包含全部检测参数。错误会在检测开始前终止 launch。

合法比赛配置：

```bash
ros2 launch ball_vision ball_pipeline.launch.py mode:=competition \
  config:="$PWD/ros2_ws/src/ball_vision/config/competition.yaml" \
  video:="$PWD/assets/clip_a.mp4"
```

两类错误样例：

```bash
ros2 launch ball_vision ball_pipeline.launch.py mode:=competition \
  config:="$PWD/cases/params/wrong_node.yaml" video:="$PWD/assets/clip_a.mp4"
# Invalid detector config ...: expected top-level node 'detector', found ['old_detector']

ros2 launch ball_vision ball_pipeline.launch.py mode:=competition \
  config:="$PWD/cases/params/wrong_type.yaml" video:="$PWD/assets/clip_a.mp4"
# Invalid detector config ...: minimum_fill must be a float, got int (1)
```

调试模式省略 `config:=` 时使用 `config/debug.yaml`。循环播放片段 A 并在运行中改参：

```bash
ros2 launch ball_vision ball_pipeline.launch.py mode:=debug \
  video:="$PWD/assets/clip_a.mp4" loop:=true fps:=30.0 trace_dir:=runs/task02_debug
ros2 param set --no-daemon --spin-time 5 /detector minimum_fill 1.0
ros2 param get --no-daemon --spin-time 5 /detector minimum_fill
```

`config/debug.yaml` 里的 0.58 是显式写入的，不能证明节点默认值。显式传入省略 `minimum_fill` 的配置时，由节点声明默认值补上：

```bash
ros2 launch ball_vision ball_pipeline.launch.py mode:=debug \
  config:="$PWD/cases/params/debug_missing_fill.yaml" \
  video:="$PWD/assets/clip_a.mp4" loop:=false
# [detector-1] [INFO] ... [detector]: Effective minimum_fill=0.58
```

`loop:=true` 时 `source.csv` 的帧号跨轮累加；片段 A 每轮 116 帧，第 k 轮的第 80 帧是 `116*k+80`。用 `source.csv` 的帧号取时间戳，再到 `preview.csv` 查同一时间戳的检测记录：

```bash
S=$(awk -F, '$1==80{print $2}' runs/task02_debug/source.csv | tr -d '\r')
grep "^$S," runs/task02_debug/preview.csv
```

本次实跑证据：

| 轮次 | 视频帧 | source 帧 | `stamp_ns` | `minimum_fill` | 检测数 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 80 | 80 | 1796118795655063331 | 0.58 | 1 |
| 7 | 80 | 776 | 1796118818855062023 | 1.0 | 0 |

比赛模式必须显式提供完整配置并通过预检，不能依赖默认值；调试模式可省略配置使用 `debug.yaml` 的 0.58，也可显式局部覆盖（如 `explicit_default.yaml`）；显式配置省略 `minimum_fill` 时使用节点默认 0.58，任何显式配置仍会校验。运行中改参只用于调试，确认后应写回配置并重启。

完整日志、`frame80_before_after.csv` 和说明见 [`submission/task02/`](submission/task02/)。

## 任务三　保存训练快照与复查录像

预览节点提供 `/preview/save_snapshot`，类型为 `std_srvs/srv/Trigger`。`snapshot_input:=true` 时它订阅 `/ball/debug_image` 并缓存最新标注图；服务把缓存写到 `snapshot_dir`，默认 `runs/snapshots/`。没有缓存时返回 `success=False`，有缓存时返回保存路径。

启动时暂停供图，先验证无图像应答：

```bash
ros2 launch ball_vision ball_pipeline.launch.py video:="$PWD/assets/clip_a.mp4" \
  paused:=true fps:=2.0 snapshot_input:=true review:=true
ros2 service call /preview/save_snapshot std_srvs/srv/Trigger
# success=False, message='No annotated image received yet'
```

恢复供图，等预览进入 `STATE DETECTED` 后再次调用；`fps:=2.0` 便于在检测帧的缓存窗口内调用，必要时重复调用直到保存到带绿圈的图：

```bash
ros2 param set --no-daemon --spin-time 5 /video_source paused false
ros2 service call /preview/save_snapshot std_srvs/srv/Trigger
# success=True, message='Saved .../runs/snapshots/snapshot_....png'
```

保存结果见 [annotated_snapshot.png](submission/task03/annotated_snapshot.png)。动作名 `/ball/review`，类型 `ball_review_interfaces/action/ReviewBag`；`review:=true` 时动作服务器随链路启动。两次复查：

```bash
ros2 run ball_vision review_client "$PWD/assets/reference_bag" --start-frame 75 --frame-count 30
ros2 run ball_vision review_client "$PWD/assets/reference_bag" --start-frame 15 --frame-count 90 --cancel-after 0.5
```

本次结果：完整复查反馈 `10/2`、`20/2`、`30/6`（帧数/检测数），终态 `SUCCEEDED`，共 30 帧、6 次检测；取消复查反馈 `10/0`、`20/0`，终态 `CANCELED`，只统计已处理的 24 帧。动作帧号从 0 开始。

保存快照用服务，因为它是一次短请求-响应，调用方只需立即得到成功与否和文件路径；复查录像用动作，因为处理时间长，需要进度反馈并支持中途取消。

完整应答、动作输出和说明见 [`submission/task03/`](submission/task03/)。

## 任务四　验证预览实时性与复盘完整性

预览结果有效期取 **100 ms**：从原图 `header.stamp` 到预览收到对应检测结果，超过即视为过期。预览面向场边操作者实时观察；训练复盘使用录包中的全部原图，不依赖预览是否跳帧。

统一条件为 30 FPS、单帧处理至少 50 ms、Best Effort、订阅深度 1。运行前停止其他视觉链路，每次使用新目录：

```bash
python3 ros2_ws/scripts/benchmark.py assets/clip_a.mp4 runs/task04_a_fifo --policy fifo --valid-age-ms 100
python3 ros2_ws/scripts/benchmark.py assets/clip_a.mp4 runs/task04_a_latest --policy latest --valid-age-ms 100
python3 ros2_ws/scripts/benchmark.py assets/clip_b.mp4 runs/task04_b_latest --policy latest --valid-age-ms 100
```

fifo 是现有基线：`detector` 应用层队列最多保留 10 个待处理帧，满时丢最旧。latest 只保留 1 个待处理槽，新帧覆盖旧待处理帧；原图仍由 `ros2 bag record` 独立保存，因此复盘不缺源图。

| 片段 | 策略 | 发布 | 处理 | 跳过 | 预览收到 | 有效期内 | P95 | 原图入包 | 缺录 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | fifo | 116 | 85 | 31 | 85 | 2 | 465.33 ms | 116 | 0 |
| A | latest | 116 | 76 | 40 | 76 | 76 | 83.48 ms | 116 | 0 |
| B | latest | 101 | 67 | 34 | 67 | 66 | 84.27 ms | 101 | 0 |

是否满足预览要求按 P95 ≤ 100 ms 判定；B 仍有 1 帧超过 100 ms，已单独列出。latest 在 A 上把 P95 从 465.33 ms 降到 83.48 ms，有效结果从 2/85 提高到 76/76，代价是多跳过 9 帧，对实时预览可接受。B 复验 P95 84.27 ms、66/67 有效、原图 101/101 入包且缺录 0，支持选择 latest。

暂停恢复用循环链路单独观察：暂停 `/video_source` 约 2 s 后恢复，约 0.09 s 进入 `STALE`，约 0.49 s 进入 `STREAM_LOST`；恢复供图后约 0.004 s 重新收到结果。完整状态见 [pause_resume.txt](submission/task04/pause_resume.txt)。

`summary.csv` 记录发布、处理、跳过、有效结果、年龄 P95、原图入包和缺录；`missing_raw.csv` 列出缺录源帧。三次数据已填入 [测量记录表](submission/task04-metrics.csv)，汇总与结论见 [submission/task04/summary.md](submission/task04/summary.md)。

## 素材与提交

[素材说明与来源](assets/README.md)列出两段输入、验收帧和录包构成。不要提交 `build/`、`install/`、`log/` 或运行时生成的录包。可用 [测量记录表](submission/task04-metrics.csv)填写 A 的两组和 B 的复验。修改个人 README，列出你提交的四题入口和复跑参数。

节点框架源于 RT 视觉组 [篮球检测 ROS 2 示范](https://github.com/Ecrypted-Data/rt-basketball-output-lab/tree/bf48abf5de2e0d5f32d2bb0fd86c30b7080580d9/ros2_ws)。本仓库使用另两段录像和相应的起始配置。
