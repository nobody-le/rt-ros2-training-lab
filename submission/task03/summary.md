# 任务三证据

## 快照服务

服务名 `/preview/save_snapshot`，类型 `std_srvs/srv/Trigger`。`snapshot_input:=true` 时预览节点缓存 `/ball/debug_image` 的最新一帧；服务把缓存写成 PNG 到 `snapshot_dir`（默认 `runs/snapshots/`）。

尚未收到图像时（链路启动后保持 `paused:=true`）：

```text
std_srvs.srv.Trigger_Response(success=False, message='No annotated image received yet')
```

收到带检测圈的图像后：

```text
std_srvs.srv.Trigger_Response(success=True, message='Saved .../runs/snapshots/snapshot_20261201-225107_617929.png')
```

保存的标注图见 `annotated_snapshot.png`，球上有绿色检测圈。完整应答见 `snapshot_no_image.txt` 和 `snapshot_saved.txt`；运行记录见 `launch.log`。

## 复查动作

动作名 `/ball/review`，类型 `ball_review_interfaces/action/ReviewBag`。启动链路时加 `review:=true`，用 `review_client` 发起两次复查。

完整跑完：

```text
Goal accepted
Feedback: 10 frames, 2 detections
Feedback: 20 frames, 2 detections
Feedback: 30 frames, 6 detections
Status: SUCCEEDED
Result: Completed requested segment; frames=30; detections=6
```

处理中取消：

```text
Goal accepted
Feedback: 10 frames, 0 detections
Feedback: 20 frames, 0 detections
Cancellation acknowledged
Status: CANCELED
Result: Canceled; these counts are partial; frames=24; detections=0
```

完整输出见 `review_complete.txt` 和 `review_cancel.txt`。

## 为什么这样选

保存快照用服务：它是一次短请求-响应，调用方只需要立即得到是否成功和文件路径。

复查录像用动作：处理时间长，需要进度反馈，并要支持中途取消。

完整启动命令和复跑入口见仓库根目录 README 的任务三。
