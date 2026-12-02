# 任务二证据

## 配置

| 文件 | 用途 | `minimum_fill` |
| --- | --- | --- |
| `ros2_ws/src/ball_vision/config/debug.yaml` | 调试基线；`mode:=debug` 省略 `config:=` 时使用 | 0.58 |
| `ros2_ws/src/ball_vision/config/competition.yaml` | 比赛配置；必须显式传入 | 0.58 |
| `cases/params/debug_missing_fill.yaml` | 调试局部配置；显式传入且省略 `minimum_fill` | 未写（节点默认 0.58） |

启动入口在创建任何节点前校验配置：顶层节点必须是 `detector`，参数名必须已知，`minimum_fill` 必须是 `[0, 1]` 内的浮点数，比赛配置必须包含全部检测参数。

## 比赛模式

合法配置启动：

```text
[INFO] [launch.user]: Detector config mode=competition path=.../config/competition.yaml
[detector-1] [INFO] ... [detector]: Effective minimum_fill=0.58
```

完整记录见 `competition_valid.log`。

错误样例 1，节点名写错：

```text
[ERROR] [launch]: Caught exception in launch (see debug for traceback): Invalid detector config .../cases/params/wrong_node.yaml: expected top-level node 'detector', found ['old_detector']
```

错误样例 2，阈值写成整数：

```text
[ERROR] [launch]: Caught exception in launch (see debug for traceback): Invalid detector config .../cases/params/wrong_type.yaml: minimum_fill must be a float, got int (1)
```

比赛模式未给配置：

```text
[ERROR] [launch]: Caught exception in launch (see debug for traceback): Competition mode requires config:=<validated YAML>
```

两类错误都在节点启动前终止，完整输出见 `competition_wrong_node.log`、`competition_wrong_type.log`、`competition_missing_config.log`。

## 调试模式与运行中改参

省略 `config:=` 时回落到 `debug.yaml`：

```text
[INFO] [launch.user]: Detector config mode=debug path=.../config/debug.yaml
[detector-1] [INFO] ... [detector]: Effective minimum_fill=0.58
```

`debug.yaml` 显式写了 0.58，省略 `config:=` 只能证明用了这份配置。为单独验证节点内建的默认值，显式传入省略 `minimum_fill` 的配置：

```bash
ros2 launch ball_vision ball_pipeline.launch.py mode:=debug \
  config:="$PWD/cases/params/debug_missing_fill.yaml" \
  video:="$PWD/assets/clip_a.mp4" loop:=false
```

```text
[INFO] [launch.user]: Detector config mode=debug path=.../cases/params/debug_missing_fill.yaml
[detector-1] [INFO] ... [detector]: Effective minimum_fill=0.58
```

该配置只写其余四个参数，`minimum_fill` 由节点的 `declare_parameters` 默认值补上。完整日志见 `debug_default_missing_fill.log`。

运行中改为浮点 `1.0`：

```text
Set parameter successful
Double value is: 1.0
```

片段 A 每轮 116 帧，`loop:=true` 时 `source.csv` 帧号跨轮累加。第 1 轮第 80 帧对应 `source.csv` 的 80，第 7 轮第 80 帧对应 `116 × 6 + 80 = 776`。按 `source.csv` 的时间戳在 `preview.csv` 查检测结果：

| 轮次 | 视频帧 | source 帧 | `stamp_ns` | `minimum_fill` | preview 检测数 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 80 | 80 | 1796118795655063331 | 0.58 | 1 |
| 7 | 80 | 776 | 1796118818855062023 | 1.0 | 0 |

机器可读版本见 `frame80_before_after.csv`；参数服务输出见 `debug_param_set.log` 和 `debug_param_get.log`。`competition_valid.log` 与 `debug_runtime.log` 在 Ctrl-C 处截断，省略 rclpy 关闭时的堆栈输出。

## 何时显式配置

- 比赛：必须显式传入完整配置并通过预检，不允许悄悄使用默认值。
- 调试：可以省略配置，回落到 `debug.yaml` 的 0.58；也可以显式局部覆盖（如 `cases/params/explicit_default.yaml`），仍会经过同一套校验。
- 运行中改参只用于调试；确认后的值应写回配置并重新启动，避免比赛时依赖临时参数。
