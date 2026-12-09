import React, { useCallback, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

async function api(path, opts) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.summary || data.detail || res.statusText);
  return data;
}

const NAV = [
  ["/", "器件一览"],
  ["/wave", "波形节选"],
  ["/scoreboard", "读写对拍"],
  ["/serial", "串行提交"],
  ["/flags", "满空灯位"],
  ["/levels", "水位刻度"],
  ["/synth", "综合体检"],
  ["/suite", "合取总评"],
  ["/contrast", "对照说明"],
];

function Board({ title, data, err, busy, onRefresh, extra }) {
  return (
    <section className="board">
      <div className="toolbar">
        {onRefresh && (
          <button type="button" disabled={busy} onClick={onRefresh}>
            {busy ? "处理中…" : "刷新"}
          </button>
        )}
        {extra}
      </div>
      {err && <p className="err">{err}</p>}
      {data?.ok === true && <span className="badge ok">通过</span>}
      {data?.ok === false && <span className="badge bad">未通过</span>}
      <h2 style={{ fontFamily: "var(--font-display)", margin: "0.55rem 0 0.35rem" }}>
        {data?.title || title}
      </h2>
      <p className="summary">{data?.summary || (busy ? "读取中…" : "暂无数据")}</p>
      {!!data?.lines?.length && (
        <ul className="lines">
          {data.lines.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      )}
      {data?.report && <div className="report">{data.report}</div>}
      {data?.table?.headers && (
        <table>
          <thead>
            <tr>
              {data.table.headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(data.table.rows || []).map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function useUi(path, deps = [], method = "GET") {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api(path, method === "POST" ? { method: "POST", body: "{}" } : undefined);
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [path, method]);
  useEffect(() => {
    if (method === "GET") load();
  }, [load, method, ...deps]);
  return { data, err, busy, load };
}

function CatalogPage() {
  const { data, err, busy, load } = useUi("/api/catalog");
  return <Board title="器件一览" data={data} err={err} busy={busy} onRefresh={load} />;
}

function WavePage() {
  const { data, err, busy, load } = useUi("/api/wave", [], "POST");
  return (
    <Board
      title="波形节选"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <button type="button" disabled={busy} onClick={load}>
          跑波形
        </button>
      }
    />
  );
}

function ScorePage() {
  const { data, err, busy, load } = useUi("/api/scoreboard");
  return <Board title="读写对拍" data={data} err={err} busy={busy} onRefresh={load} />;
}

function SerialPage() {
  const { data, err, busy, load } = useUi("/api/serial");
  const [running, setRunning] = useState(false);
  const [runErr, setRunErr] = useState("");

  const runGate = useCallback(async () => {
    setRunning(true);
    setRunErr("");
    try {
      await api("/api/serial", { method: "POST", body: "{}" });
      await load();
    } catch (e) {
      setRunErr(String(e.message || e));
    } finally {
      setRunning(false);
    }
  }, [load]);

  return (
    <Board
      title="串行提交对拍"
      data={data}
      err={err || runErr}
      busy={busy || running}
      onRefresh={load}
      extra={
        <button type="button" disabled={busy || running} onClick={runGate}>
          {running ? "双档对拍运行中…" : "重跑串行对拍"}
        </button>
      }
    />
  );
}

function FlagsPage() {
  const { data, err, busy, load } = useUi("/api/flags");
  return <Board title="满空灯位" data={data} err={err} busy={busy} onRefresh={load} />;
}

function LevelsPage() {
  const { data, err, busy, load } = useUi("/api/levels");
  return <Board title="水位刻度" data={data} err={err} busy={busy} onRefresh={load} />;
}

function SynthPage() {
  const { data, err, busy, load } = useUi("/api/synth", [], "POST");
  return (
    <Board
      title="综合体检"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <button type="button" disabled={busy} onClick={load}>
          跑综合
        </button>
      }
    />
  );
}

function SuitePage() {
  const { data, err, busy, load } = useUi("/api/suite", [], "POST");
  return (
    <Board
      title="合取总评"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <button type="button" disabled={busy} onClick={load}>
          跑合取
        </button>
      }
    />
  );
}

function ContrastPage() {
  const { data, err, busy, load } = useUi("/api/contrast");
  return <Board title="对照说明" data={data} err={err} busy={busy} onRefresh={load} />;
}

function Shell({ children }) {
  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          纹深
          <small>把同步队列的读写节拍、满空灯位和综合结果放在一张可核对的工作台上。</small>
        </div>
        <nav>
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="work">
        <div className="topbar">
          <h1>队列器件工作台</h1>
          <p>页面只展示摘要、条目和表格，不展示原始结构包。</p>
        </div>
        {children}
      </main>
    </div>
  );
}

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<CatalogPage />} />
        <Route path="/wave" element={<WavePage />} />
        <Route path="/scoreboard" element={<ScorePage />} />
        <Route path="/serial" element={<SerialPage />} />
        <Route path="/flags" element={<FlagsPage />} />
        <Route path="/levels" element={<LevelsPage />} />
        <Route path="/synth" element={<SynthPage />} />
        <Route path="/suite" element={<SuitePage />} />
        <Route path="/contrast" element={<ContrastPage />} />
      </Routes>
    </Shell>
  );
}
