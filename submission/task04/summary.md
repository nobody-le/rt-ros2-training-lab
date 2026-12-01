# 任务四证据

预览结果有效期取 **100 ms**：原图发布时的 `header.stamp` 到预览收到对应检测结果之间最多接受 100 ms，超过即视为过期。本表以结果年龄 P95 不超过 100 ms 作为“满足预览要求”的判据，同时单列有效结果数；B 仍有 1 帧超过 100 ms。

统一条件：30 FPS、`simulated_delay_ms=50`、Best Effort、订阅深度 1。fifo 在 `detector` 应用层队列最多保留 10 个待处理帧，满时丢最旧；latest 只保留 1 个待处理槽，新帧覆盖旧待处理帧。原图由 `ros2 bag record` 独立订阅 `/camera/image_raw` 保存，不经过该丢弃策略。

| 片段 | 策略 | 发布 | 处理 | 跳过 | 预览收到 | 有效期内 | 年龄 P95 | 原图入包 | 缺录 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | fifo | 116 | 85 | 31 | 85 | 2 | 465.33 ms | 116 | 0 |
| A | latest | 116 | 76 | 40 | 76 | 76 | 83.48 ms | 116 | 0 |
| B | latest | 101 | 67 | 34 | 67 | 66 | 84.27 ms | 101 | 0 |

## 暂停恢复

暂停 `/video_source` 约 2.002 s 后恢复，预览状态：

```text
pause at 1796138491.961 success=True
resume at 1796138493.963 success=True
STATE DETECTED       1796138491.935
STATE STALE          1796138492.054
STATE STREAM_LOST    1796138492.454
STATE DETECTED       1796138493.967
STATE NO_DETECTION   1796138494.034
```

暂停后约 0.09 s 进入 `STALE`，约 0.49 s 进入 `STREAM_LOST`；恢复供图后约 0.004 s 重新收到结果并退出丢失状态。完整记录见 `pause_resume.txt`。

## 结论

- 预览给场边操作者实时观察；训练复盘则回放录包中的全部原图，不依赖预览是否跳帧。
- 旧帧在 `detector` 的应用层待处理队列里舍弃：fifo 在 10 帧满后丢最旧，latest 直接用新帧覆盖唯一待处理槽。
- 支持选择 latest 的结果：A 的年龄 P95 从 465.33 ms 降到 83.48 ms，有效结果从 2/85 提高到 76/76；代价是处理 76 帧、跳过 40 帧（fifo 为 85/31），对实时预览可接受。
- 片段 B 的 latest 复验为 P95 84.27 ms、66/67 帧有效、原图 101/101 入包且缺录 0，支持该选择；1 帧超期说明仍有尾部抖动，但没有改变 P95 结论。

原始摘要见 `a_fifo_summary.csv`、`a_latest_summary.csv`、`b_latest_summary.csv`，缺录明细见对应 `*_missing_raw.csv`；三次数据已填入 `submission/task04-metrics.csv`。
