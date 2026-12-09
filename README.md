# 纹深（syncfifo）

同步队列器件观测台：波形仿真通过 ∧ 综合无锁存器 ∧ 读写对拍与满空灯位一致。
新增串行提交双权威对拍：同一固定比特流分别按**起始提交**与**结束提交**入账，
两套边界字与入队节拍互斥相反，且波形标记、对拍台账、对外队列字三者一致。

## 目录

- `rtl/` 器件与参数头（存储体、指针、灯位、并行顶层、串行拼字 `serial_commit_rx`、串行队列顶层 `serial_fifo_top`）
- `tb/` 主激励 + 水位刻度激励 + 串行提交双档对拍激励 `tb_serial_commit.v`
- `scripts/` 仿真 / 综合 / 刻度 / 串行对拍脚本（`run_serial.sh` 可单独跑串行门禁）
- `harness/` 合取门禁与日志解析；`serial_model.py` 是串行对拍的唯一真值源与夹具生成器，`serial_check.py` 是独立 checker
- `harness/policies/serial_start_commit/`、`harness/policies/serial_stop_commit/` 两档策略的期望轨迹 `expected_trace.json` 与说明
- `backend/` 控制面（只回摘要字段，含 `/api/serial` GET/POST）
- `frontend/` 中文观测页（导航“串行提交”）
- `data/fixtures/` 水位真值、用例名与串行比特夹具 `serial_slots.hex` / `serial_bitstream.txt` / `serial_policy_tables.txt`
- `data/runs/` 运行日志、VCD 波形、`serial_report.json`、`serial_marks.csv`、`serial_wave_marks.txt`（挂载卷）

## 串行提交对拍（本题新增）

同一串 68 槽/遍的固定比特流连灌两遍：

| 权威档位 | 规则 | 第一遍边界字 | 入队槽（相位） |
| --- | --- | --- | --- |
| `serial_start_commit`（起始提交） | 起始事件锚定其后 8 比特窗，窗满拼字入队；结束事件不改这笔账 | `A5 5A C3 3C F0 0F 96 69` | 8,16,…,64（相位 0） |
| `serial_stop_commit`（结束提交） | 仅结束事件成立时把窗前 8 比特拼字入队；起始事件不提前入账 | `52 AD 61 1E F8 07 CB 34` | 10,18,…,66（相位 2） |

两档同序号字全部互异、16 字互不相交、节拍恒差 2 槽——是两套相反的边界账，
不是同字只换显形早晚。并行整字口（队列 B 的 `B0..B5`）在两档下逐字一致、互不串改；
第二遍重灌与第一遍完全一致。VCD 上标出 start/stop 事件、`rx_commit` 提交拍与
`enq_beat` 入队拍；串行 RTL 经 Yosys 综合无锁存器。侧口阈值钉锁与满后溢钉仍由
既有 `tb_level_marks` 门禁覆盖，串行题不并题。

本地单跑：

```bash
bash scripts/run_serial.sh   # 生成夹具/期望 -> 双档仿真 -> 串行综合 -> 29 项 checker
```

## 起栈

```bash
docker compose up -d --build
```

- 观测页 http://127.0.0.1:9800
- 控制面 http://127.0.0.1:14800/api/health
- 串行页 http://127.0.0.1:9800/serial （或导航“串行提交”）

## 导航

器件一览 · 波形节选 · 读写对拍 · **串行提交** · 满空灯位 · 水位刻度 · 综合体检 · 合取总评 · 对照说明
