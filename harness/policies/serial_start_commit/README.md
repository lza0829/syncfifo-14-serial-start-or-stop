# serial_start_commit（起始提交）

串行提交权威档位之一，对应 RTL `rtl/serial_commit_rx.v` 中 `authority == 1'b0` 分支，
Testbench 以 `+COMMIT_MODE=0` 选择，波形输出 `data/runs/serial_start.vcd`。

## 纪律

起始事件（`start_evt` 与 `ser_tick` 同拍）一旦成立，就**锚定起始槽之后的 8 个比特窗**；
窗内按 LSB-first 拼字，第 8 个后置比特被采样的同一拍产生 `rx_commit`，字写入队列甲。
若该拍同时是下一个起始事件（槽 8/16/…/56 的双角色边界），旧窗先按满窗关账，再重置
计数器重新锚定。**结束事件不得改这笔账。**

## 固定夹具上的边界账（第一遍，68 槽）

| rec | 入队槽 | 边界字 |
| --- | --- | --- |
| 0 | 8 | `A5` |
| 1 | 16 | `5A` |
| 2 | 24 | `C3` |
| 3 | 32 | `3C` |
| 4 | 40 | `F0` |
| 5 | 48 | `0F` |
| 6 | 56 | `96` |
| 7 | 64 | `69` |

入队槽相位为 `0 mod 8`；连灌第二遍在全局槽 76…132 重复同一组字与节拍。

## 机器真值

`expected_trace.json` 由 `harness/serial_model.py gen` 从
`data/fixtures/serial_slots.hex` 单一夹具生成，含两遍共 16 条提交记录
（pour / local_slot / global_slot / word / src）。`harness/serial_check.py`
把 TB 的 `SER_COMMIT` / `SER_QA_ENQ` / `SER_QA_POP` 日志与本文件逐条对拍。
