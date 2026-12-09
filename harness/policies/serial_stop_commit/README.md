# serial_stop_commit（结束提交）

串行提交权威档位之一，对应 RTL `rtl/serial_commit_rx.v` 中 `authority == 1'b1` 分支，
Testbench 以 `+COMMIT_MODE=1` 选择，波形输出 `data/runs/serial_stop.vcd`。

## 纪律

每个槽都把当前比特移入 LSB-first 移位寄存器；**只有结束事件**（`stop_evt` 与
`ser_tick` 同拍）成立时，才把移位寄存器中“结束槽之前 8 个比特”拼好的字节
产生 `rx_commit` 写入队列甲。起始事件不产生任何入账，也不改变窗口划分。

## 固定夹具上的边界账（第一遍，68 槽）

| rec | 入队槽（=结束槽） | 边界字 |
| --- | --- | --- |
| 0 | 10 | `52` |
| 1 | 18 | `AD` |
| 2 | 26 | `61` |
| 3 | 34 | `1E` |
| 4 | 42 | `F8` |
| 5 | 50 | `07` |
| 6 | 58 | `CB` |
| 7 | 66 | `34` |

入队槽相位为 `2 mod 8`，相对起始提交档恒晚 2 槽；两套 8 字表互不相交、
同序号字全部互异——是同一比特流上两套相反的边界划分，不是同字只换显形早晚。
连灌第二遍在全局槽 78…134 重复同一组字与节拍。

## 机器真值

`expected_trace.json` 由 `harness/serial_model.py gen` 从
`data/fixtures/serial_slots.hex` 单一夹具生成，含两遍共 16 条提交记录
（pour / local_slot / global_slot / word / src）。`harness/serial_check.py`
把 TB 的 `SER_COMMIT` / `SER_QA_ENQ` / `SER_QA_POP` 日志与本文件逐条对拍。
