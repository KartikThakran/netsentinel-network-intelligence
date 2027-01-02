import React, { useEffect, useState, useCallback } from "react";
import { createRoot } from "react-dom/client";
import {
  Shield,
  Activity,
  Radio,
  TriangleAlert,
  Database,
  FlaskConical,
  Search,
  ArrowUpRight,
  Play,
  RefreshCw,
  X,
  Check,
  ChevronRight,
  PanelLeftClose,
  Upload,
  Lock,
  Network,
  Clock,
  ExternalLink,
} from "lucide-react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  BarChart,
  Bar,
} from "recharts";
import "./style.css";
type FlowEvent = {
  id: string;
  timestamp: string;
  src_ip: string;
  dst_ip: string;
  category: string;
  severity: string;
  risk: number;
  status: string;
  source: string;
  flow: Record<string, unknown>;
  prediction: Record<string, number | string>;
  explanation?: { feature: string; contribution: number; value: number }[];
  audit?: { action: string; at: string }[];
};
type Model = {
  version: string;
  provenance: string;
  threshold: number;
  test: Record<string, number | number[][]>;
  split: Record<string, number | string>;
  feature_importance: Record<string, number>;
  independent_evaluation: unknown;
};
type Job = {
  id: string;
  kind: string;
  status: string;
  progress: number;
  total: number;
  error: string | null;
};
type Overview = {
  total: number;
  open_alerts: number;
  critical: number;
  hosts: number;
  inference_ms: number;
  demo: boolean;
  provenance: string;
  timeline: { time: string; flows: number; risk: number }[];
  distribution: { category: string; count: number }[];
  severity: { severity: string; count: number }[];
};
const empty: Overview = {
  total: 0,
  open_alerts: 0,
  critical: 0,
  hosts: 0,
  inference_ms: 0,
  demo: true,
  provenance: "",
  timeline: [],
  distribution: [],
  severity: [],
};
const sections = [
  { name: "Overview", icon: Activity },
  { name: "Traffic explorer", icon: Network },
  { name: "Threat alerts", icon: TriangleAlert },
  { name: "Models & drift", icon: FlaskConical },
  { name: "Data pipelines", icon: Database },
];
function App() {
  const [page, setPage] = useState("Overview"),
    [overview, setOverview] = useState<Overview>(empty),
    [events, setEvents] = useState<FlowEvent[]>([]),
    [total, setTotal] = useState(0),
    [jobs, setJobs] = useState<Job[]>([]),
    [models, setModels] = useState<Model[]>([]),
    [health, setHealth] = useState<Record<string, string>>({}),
    [drift, setDrift] = useState<{
      status: string;
      rows: number;
      features: { feature: string; psi: number }[];
    }>({ status: "insufficient_data", rows: 0, features: [] }),
    [datasets, setDatasets] = useState<
      {
        name: string;
        role: string;
        status: string;
        flows: number | null;
        url: string | null;
      }[]
    >([]);
  const [query, setQuery] = useState(""),
    [severity, setSeverity] = useState(""),
    [offset, setOffset] = useState(0),
    [selected, setSelected] = useState<FlowEvent | null>(null),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false),
    [key, setKey] = useState(""),
    [draft, setDraft] = useState(""),
    [settings, setSettings] = useState(false),
    [live, setLive] = useState(true),
    [mobile, setMobile] = useState(false),
    [modelIndex, setModelIndex] = useState(0);
  const api = useCallback(
    async (path: string, options: RequestInit = {}) => {
      const r = await fetch("/api" + path, {
        ...options,
        headers: {
          ...(key ? { Authorization: "Bearer " + key } : {}),
          ...options.headers,
        },
      });
      if (!r.ok) {
        const j = await r.json().catch(() => ({ detail: r.statusText }));
        throw Error(
          typeof j.detail === "string" ? j.detail : "Request validation failed",
        );
      }
      return r.json();
    },
    [key],
  );
  const [loadedFilter, setLoadedFilter] = useState("");
  const filter = JSON.stringify([page, offset, query, severity]);
  const requestNumber = React.useRef(0);
  const refresh = useCallback(async () => {
    const generation = ++requestNumber.current;
    try {
      const [o, e, j, m, h, d, ds] = await Promise.all([
        api("/overview"),
        api(
          `/events?limit=12&offset=${offset}&q=${encodeURIComponent(query)}&severity=${severity}&alerts=${page === "Threat alerts"}`,
        ),
        api("/jobs"),
        api("/models"),
        api("/health"),
        api("/drift"),
        api("/datasets"),
      ]);
      if (generation !== requestNumber.current) return;
      setOverview(o);
      setLoadedFilter(filter);
      setEvents(e.items);
      setTotal(e.total);
      setJobs(j);
      setModels(m);
      setHealth(h);
      setDrift(d);
      setDatasets(ds);
      setError("");
    } catch (e) {
      if (generation === requestNumber.current) setError((e as Error).message);
    }
  }, [api, page, offset, query, severity]);
  useEffect(() => {
    const t = setTimeout(refresh, 200);
    return () => clearTimeout(t);
  }, [refresh]);
  useEffect(() => {
    if (!live) return;
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh, live]);
  useEffect(() => {
    if (!notice) return;
    const t = setTimeout(() => setNotice(""), 6000);
    return () => clearTimeout(t);
  }, [notice]);
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelected(null);
        setSettings(false);
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  async function replay() {
    setBusy(true);
    try {
      await api("/demo/replay", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ count: 500 }),
      });
      setNotice("500 synthetic flows queued for detection.");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function inspect(id: string) {
    try {
      setSelected(await api("/events/" + id));
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function status(value: string) {
    if (!selected) return;
    try {
      await api("/events/" + selected.id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: value }),
      });
      await inspect(selected.id);
      await refresh();
      setNotice("Alert " + value);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function upload(file: File, source: string) {
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      await api("/upload?source=" + source, { method: "POST", body });
      setNotice("Sensor data queued for detection");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const model = models[modelIndex];
  const attacks = overview.distribution.filter((d) => d.category !== "Benign");
  const num = (n: number) => n.toLocaleString();
  function table() {
    if (loadedFilter !== filter)
      return <div className="empty">Loading traffic…</div>;
    return (
      <>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Observed / UTC</th>
                <th>Source → destination</th>
                <th>Detection</th>
                <th>Risk</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.id} onClick={() => inspect(e.id)}>
                  <td className="mono">
                    {new Date(e.timestamp).toISOString().slice(11, 19)}
                    <small>{e.source}</small>
                  </td>
                  <td className="mono">
                    {e.src_ip}
                    <small>
                      → {e.dst_ip}:{String(e.flow.dst_port)}
                    </small>
                  </td>
                  <td>
                    <span className={"dot " + e.severity} />
                    {e.category}
                    <small>{e.severity} severity</small>
                  </td>
                  <td>
                    <div className="risk">
                      <span>{e.risk.toFixed(0)}</span>
                      <i
                        style={{ width: e.risk + "%" }}
                        className={e.severity}
                      />
                    </div>
                  </td>
                  <td>
                    <span className={"status " + e.status}>{e.status}</span>
                  </td>
                  <td>
                    <button
                      className="icon-button"
                      aria-label={"Investigate flow " + e.id}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        inspect(e.id);
                      }}
                    >
                      <ArrowUpRight size={17} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!events.length && (
          <div className="empty">
            <Radio />
            <h3>No matching traffic</h3>
            <p>
              Replay a demo or adjust your filters to begin an investigation.
            </p>
          </div>
        )}
        <div className="table-footer">
          <span>{num(total)} matching flows</span>
          <div>
            <button
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - 12))}
            >
              Previous
            </button>
            <span>{Math.floor(offset / 12) + 1}</span>
            <button
              disabled={offset + 12 >= total}
              onClick={() => setOffset(offset + 12)}
            >
              Next
            </button>
          </div>
        </div>
      </>
    );
  }
  return (
    <div className="app">
      <aside className={mobile ? "sidebar expanded" : "sidebar"}>
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setPage("Overview");
          }}
        >
          <span className="brand-mark">
            <Shield size={25} />
          </span>
          <span>
            NetSentinel<small>Network intelligence</small>
          </span>
        </a>
        <div className="workspace">
          <span className="workspace-icon">N</span>
          <div>
            Security workspace<small>Local & cloud observability</small>
          </div>
          <ChevronRight size={15} />
        </div>
        <nav aria-label="Main navigation">
          {sections.map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={page === name ? "active" : ""}
              onClick={() => {
                setPage(name);
                setOffset(0);
                setMobile(false);
              }}
            >
              <Icon size={19} />
              {name}
              {name === "Threat alerts" && overview.open_alerts > 0 && (
                <b>{num(overview.open_alerts)}</b>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sensor">
            <span
              className={
                "dot " + (health.worker === "online" ? "healthy" : "high")
              }
            />
            <div>
              Detection worker<small>{health.worker || "Connecting…"}</small>
            </div>
            <Radio size={17} />
          </div>
          <button
            className="operator"
            onClick={() => {
              setDraft("");
              setSettings(true);
            }}
          >
            <span className="avatar">
              <Lock size={17} />
            </span>
            <span>
              {key ? "Operator session" : "Guest analyst"}
              <small>
                {key ? "Token stored in memory" : "Read access + demo replay"}
              </small>
            </span>
            <ChevronRight size={16} />
          </button>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <button
            className="mobile-menu icon-button"
            aria-label="Toggle navigation"
            onClick={() => setMobile(!mobile)}
          >
            <PanelLeftClose size={20} />
          </button>
          <span>
            Workspace <ChevronRight size={14} /> <strong>{page}</strong>
          </span>
          <div>
            <span className="health-pill">
              <span
                className={
                  "dot " + (health.status === "ok" ? "healthy" : "high")
                }
              />
              {health.status === "ok" ? "System connected" : "Connecting"}
            </span>
            <button
              className="icon-button"
              aria-label="Refresh data"
              onClick={refresh}
            >
              <RefreshCw size={17} />
            </button>
            <span className="avatar">KT</span>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <p className="section-label">Network operations</p>
              <h1>{page === "Overview" ? "Your network, in focus." : page}</h1>
              <p>
                {page === "Overview"
                  ? "Follow the traffic. Surface the unusual. Investigate with context."
                  : page === "Traffic explorer"
                    ? "Search observed flows and trace the evidence behind each prediction."
                    : page === "Threat alerts"
                      ? "Prioritize detections, inspect contributing signals, and track resolution."
                      : page === "Models & drift"
                        ? "Measured performance, model provenance, and changes in network behavior."
                        : "Bring traffic into a validated, resumable detection pipeline."}
              </p>
            </div>
            <button
              className="primary"
              onClick={replay}
              disabled={busy || !overview.demo}
            >
              <Play size={16} />
              {busy ? "Queuing…" : "Replay demo traffic"}
            </button>
          </div>
          <div className="demo-banner">
            <FlaskConical size={17} />
            <span>
              <strong>
                {overview.demo
                  ? "Interactive research demo."
                  : "Private sensor workspace."}
              </strong>{" "}
              {overview.demo
                ? "Replay traffic is synthetic; predictions run through a trained hybrid model. "
                : "Sensor predictions require analyst validation. "}
              {overview.provenance === "synthetic-demo"
                ? "CIC benchmark validation is pending."
                : overview.provenance}
            </span>
            <span
              className="live-toggle"
              onClick={() => setLive(!live)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter") setLive(!live);
              }}
            >
              <span className={"dot " + (live ? "healthy" : "low")} />
              {live ? "Updating every 5s" : "Updates paused"}
            </span>
          </div>
          {error && (
            <div role="alert" className="error">
              {error}
              <button onClick={() => setError("")} aria-label="Dismiss error">
                <X size={16} />
              </button>
            </div>
          )}
          {notice && (
            <div role="status" className="notice">
              <Check size={16} />
              {notice}
            </div>
          )}
          {page === "Overview" && (
            <>
              <div className="stats">
                <Stat
                  title="Observed flows"
                  value={num(overview.total)}
                  sub="Retained in this workspace"
                  icon={<Activity />}
                />
                <Stat
                  title="Open detections"
                  value={num(overview.open_alerts)}
                  sub={`${overview.critical} require critical review`}
                  icon={<Shield />}
                  accent="amber"
                />
                <Stat
                  title="Source hosts"
                  value={num(overview.hosts)}
                  sub="Distinct addresses observed"
                  icon={<Network />}
                />
                <Stat
                  title="Inference / flow"
                  value={overview.inference_ms.toFixed(2)}
                  unit="ms"
                  sub="Measured batch average"
                  icon={<Clock />}
                />
              </div>
              <div className="chart-grid">
                <section className="panel traffic-panel">
                  <div className="panel-head">
                    <div>
                      <h2>Network activity</h2>
                      <p>Flow volume across observed event time</p>
                    </div>
                    <span className="legend">
                      <i />
                      Flows / minute
                    </span>
                  </div>
                  <div className="activity-chart">
                    {overview.timeline.length ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart
                          data={overview.timeline}
                          margin={{ left: -20, right: 15, top: 15, bottom: 0 }}
                        >
                          <defs>
                            <linearGradient
                              id="fill"
                              x1="0"
                              y1="0"
                              x2="0"
                              y2="1"
                            >
                              <stop
                                offset="0"
                                stopColor="#4779e3"
                                stopOpacity={0.25}
                              />
                              <stop
                                offset="1"
                                stopColor="#4779e3"
                                stopOpacity={0}
                              />
                            </linearGradient>
                          </defs>
                          <CartesianGrid
                            strokeDasharray="3 4"
                            vertical={false}
                            stroke="#e9edf2"
                          />
                          <XAxis
                            dataKey="time"
                            tickFormatter={(t) => t.slice(11)}
                            tickLine={false}
                            axisLine={false}
                            minTickGap={35}
                            fontSize={11}
                          />
                          <YAxis
                            tickLine={false}
                            axisLine={false}
                            fontSize={11}
                          />
                          <Tooltip labelFormatter={(v) => String(v) + " UTC"} />
                          <Area
                            type="monotone"
                            dataKey="flows"
                            stroke="#4779e3"
                            strokeWidth={2.5}
                            fill="url(#fill)"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    ) : (
                      <div className="empty">
                        <Activity />
                        <p>Replay traffic to populate the activity timeline.</p>
                      </div>
                    )}
                  </div>
                  <div className="chart-note">
                    <span className="dot healthy" />
                    Observed event timestamps •{" "}
                    {overview.demo
                      ? "Synthetic demonstration"
                      : "Private sensor traffic"}
                  </div>
                </section>
                <section className="panel">
                  <div className="panel-head">
                    <div>
                      <h2>Detection landscape</h2>
                      <p>Categories assigned by the hybrid engine</p>
                    </div>
                    <Shield size={19} />
                  </div>
                  <div className="landscape">
                    {attacks.length ? (
                      attacks.map((d, i) => (
                        <div key={d.category}>
                          <div>
                            <span>
                              <i
                                style={{
                                  background: [
                                    "#507ce0",
                                    "#df9661",
                                    "#9b85cb",
                                    "#58a7a0",
                                  ][i % 4],
                                }}
                              />
                              {d.category}
                            </span>
                            <strong>{num(d.count)}</strong>
                          </div>
                          <div className="track">
                            <i
                              style={{
                                width:
                                  Math.max(
                                    2,
                                    (d.count /
                                      Math.max(
                                        ...attacks.map((x) => x.count),
                                      )) *
                                      100,
                                  ) + "%",
                                background: [
                                  "#507ce0",
                                  "#df9661",
                                  "#9b85cb",
                                  "#58a7a0",
                                ][i % 4],
                              }}
                            />
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="empty">No detections yet</div>
                    )}
                  </div>
                  <button
                    className="text-button"
                    onClick={() => {
                      setPage("Threat alerts");
                      setOffset(0);
                    }}
                  >
                    Open threat investigation <ArrowUpRight size={16} />
                  </button>
                </section>
              </div>
              <div
                className="severity-strip"
                aria-label="Alert severity distribution"
              >
                <span>Detection severity</span>
                {["critical", "high", "medium", "low"].map((level) => (
                  <button
                    key={level}
                    onClick={() => {
                      setSeverity(level);
                      setPage("Threat alerts");
                      setOffset(0);
                    }}
                  >
                    <span className={"dot " + level} />
                    {level}
                    <strong>
                      {num(
                        overview.severity.find((s) => s.severity === level)
                          ?.count || 0,
                      )}
                    </strong>
                  </button>
                ))}
              </div>
              <section className="panel">
                <div className="panel-head">
                  <div>
                    <h2>Latest traffic signals</h2>
                    <p>
                      Every prediction includes its original flow and model
                      version
                    </p>
                  </div>
                  <button
                    className="secondary"
                    onClick={() => setPage("Traffic explorer")}
                  >
                    Explore traffic <ArrowUpRight size={15} />
                  </button>
                </div>
                {table()}
              </section>
            </>
          )}
          {(page === "Traffic explorer" || page === "Threat alerts") && (
            <section className="panel">
              <div className="filter-bar">
                <label className="search">
                  <Search size={18} />
                  <input
                    aria-label="Search IP address"
                    placeholder="Search source or destination IP…"
                    value={query}
                    onChange={(e) => {
                      setQuery(e.target.value);
                      setOffset(0);
                    }}
                  />
                </label>
                <select
                  aria-label="Severity filter"
                  value={severity}
                  onChange={(e) => {
                    setSeverity(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All severities</option>
                  {["critical", "high", "medium", "low"].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
                <span>
                  {page === "Threat alerts"
                    ? "Flagged flows only"
                    : "All observed flows"}
                </span>
              </div>
              {table()}
            </section>
          )}
          {page === "Models & drift" && (
            <>
              <div className="model-banner">
                <FlaskConical size={24} />
                <div>
                  <h2>
                    {model?.provenance === "synthetic-demo"
                      ? "Synthetic validation model"
                      : "CICIDS2017 model"}
                  </h2>
                  <p>
                    Scores describe the held-out test partition below. They do
                    not establish real-world detection performance.
                  </p>
                </div>
                <select
                  aria-label="Model version"
                  value={modelIndex}
                  onChange={(e) => setModelIndex(Number(e.target.value))}
                >
                  {models.map((m, i) => (
                    <option key={m.version} value={i}>
                      {m.version}
                    </option>
                  ))}
                </select>
              </div>
              {model && (
                <>
                  <div className="stats">
                    {["precision", "recall", "f1", "false_positive_rate"].map(
                      (k) => (
                        <Stat
                          key={k}
                          title={k.replaceAll("_", " ")}
                          value={((model.test[k] as number) * 100).toFixed(2)}
                          unit="%"
                          sub={
                            model.provenance === "synthetic-demo"
                              ? "Time-ordered synthetic holdout"
                              : "Time-ordered research holdout"
                          }
                          icon={<FlaskConical />}
                        />
                      ),
                    )}
                  </div>
                  <div className="chart-grid">
                    <section className="panel">
                      <div className="panel-head">
                        <div>
                          <h2>Model comparison</h2>
                          <p>Versioned, reproducible evaluations</p>
                        </div>
                      </div>
                      <div className="table-scroll">
                        <table>
                          <thead>
                            <tr>
                              <th>Version</th>
                              <th>F1</th>
                              <th>ROC-AUC</th>
                              <th>PR-AUC</th>
                            </tr>
                          </thead>
                          <tbody>
                            {models.map((m) => (
                              <tr key={m.version}>
                                <td className="mono">
                                  {m.version.slice(0, 15)}
                                </td>
                                {["f1", "roc_auc", "pr_auc"].map((k) => (
                                  <td key={k}>
                                    {m.test[k] === null
                                      ? "N/A"
                                      : Number(m.test[k]).toFixed(4)}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <div className="details-grid">
                        <div>
                          <small>Decision threshold</small>
                          <strong>{model.threshold.toFixed(4)}</strong>
                        </div>
                        <div>
                          <small>Embargo between splits</small>
                          <strong>{model.split.embargo_seconds} seconds</strong>
                        </div>
                        <div>
                          <small>Train / validation / test</small>
                          <strong>
                            {model.split.train} / {model.split.validation} /{" "}
                            {model.split.test}
                          </strong>
                        </div>
                        <div>
                          <small>Independent CIC evaluation</small>
                          <strong>Pending official training data</strong>
                        </div>
                      </div>
                      <h3 className="inset">Binary confusion matrix</h3>
                      <div className="matrix">
                        {(model.test.confusion_matrix as number[][])
                          .flat()
                          .map((v, i) => (
                            <div key={i}>
                              <small>
                                {
                                  [
                                    "True negative",
                                    "False positive",
                                    "False negative",
                                    "True positive",
                                  ][i]
                                }
                              </small>
                              <strong>{v}</strong>
                            </div>
                          ))}
                      </div>
                    </section>
                    <section className="panel">
                      <div className="panel-head">
                        <div>
                          <h2>Feature shift monitor</h2>
                          <p>PSI over the latest {drift.rows} flows</p>
                        </div>
                        <span
                          className={
                            "status " +
                            (drift.status === "stable" ? "observed" : "open")
                          }
                        >
                          {drift.status.replaceAll("_", " ")}
                        </span>
                      </div>
                      <div className="activity-chart">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart
                            data={drift.features}
                            layout="vertical"
                            margin={{ left: 10, right: 20 }}
                          >
                            <XAxis type="number" fontSize={11} />
                            <YAxis
                              type="category"
                              dataKey="feature"
                              width={110}
                              fontSize={11}
                            />
                            <Tooltip />
                            <Bar
                              dataKey="psi"
                              fill="#7f93bb"
                              radius={[0, 4, 4, 0]}
                            />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                      <p className="inset muted">
                        PSI above 0.20 flags a distribution change. It does not
                        prove concept drift or accuracy loss; investigate with
                        fresh labels before retraining.
                      </p>
                    </section>
                  </div>
                  <section className="panel">
                    <div className="panel-head">
                      <div>
                        <h2>Global feature importance</h2>
                        <p>
                          XGBoost training importance; inspect individual flows
                          for local TreeSHAP explanations
                        </p>
                      </div>
                    </div>
                    <div className="importance-grid">
                      {Object.entries(model.feature_importance)
                        .sort((a, b) => b[1] - a[1])
                        .map(([feature, value]) => (
                          <div key={feature}>
                            <div>
                              <span>{feature.replaceAll("_", " ")}</span>
                              <strong>{(value * 100).toFixed(1)}%</strong>
                            </div>
                            <div className="track">
                              <i
                                style={{
                                  width: value * 100 + "%",
                                  background: "#7f99c1",
                                }}
                              />
                            </div>
                          </div>
                        ))}
                    </div>
                  </section>
                </>
              )}
            </>
          )}
          {page === "Data pipelines" && (
            <>
              <div className="dataset-grid">
                {datasets.map((d) => (
                  <section className="panel dataset" key={d.name}>
                    <Database size={25} />
                    <span className="section-label">{d.role}</span>
                    <h2>{d.name}</h2>
                    <p>{d.status}</p>
                    {d.flows !== null && (
                      <strong>{num(d.flows)} retained flows</strong>
                    )}
                    {d.url && (
                      <a href={d.url} target="_blank" rel="noreferrer">
                        Official source <ExternalLink size={14} />
                      </a>
                    )}
                  </section>
                ))}
              </div>
              <section className="panel">
                <div className="panel-head">
                  <div>
                    <h2>Ingestion workspace</h2>
                    <p>
                      {overview.demo
                        ? "Sensor uploads require a private workspace."
                        : "Use the resumable CLI for large research datasets."}
                    </p>
                  </div>
                  <Upload size={20} />
                </div>
                <UploadBox
                  onUpload={upload}
                  disabled={busy || !key || overview.demo}
                />
                <div className="panel-head">
                  <div>
                    <h2>Pipeline jobs</h2>
                    <p>Durable jobs processed by the detection worker</p>
                  </div>
                  <span className="status observed">
                    {health.worker || "offline"}
                  </span>
                </div>
                <div className="jobs">
                  {jobs.length ? (
                    jobs.map((j) => (
                      <div className="job" key={j.id}>
                        <Database size={18} />
                        <div>
                          <strong>
                            {j.kind === "demo"
                              ? "Synthetic traffic replay"
                              : "Sensor ingestion"}
                          </strong>
                          <small>
                            {j.id.slice(0, 8)} · {j.progress} / {j.total} flows
                          </small>
                          {j.error && (
                            <small className="error-text">{j.error}</small>
                          )}
                        </div>
                        <div className="job-progress">
                          <i
                            style={{
                              width:
                                (j.total ? (j.progress / j.total) * 100 : 0) +
                                "%",
                            }}
                          />
                        </div>
                        <span className={"status " + j.status}>{j.status}</span>
                      </div>
                    ))
                  ) : (
                    <div className="empty">
                      No jobs yet. Start with a traffic replay.
                    </div>
                  )}
                </div>
              </section>
            </>
          )}
          <footer>
            <span>
              <Shield size={14} /> NetSentinel <span className="muted">/</span>{" "}
              Network traffic analytics & anomaly detection
            </span>
            <a
              href="https://github.com/KartikThakran/netsentinel-network-intelligence"
              target="_blank"
              rel="noreferrer"
            >
              Source & methodology <ExternalLink size={13} />
            </a>
          </footer>
        </div>
      </main>
      {selected && (
        <div className="modal-backdrop" onClick={() => setSelected(null)}>
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Flow investigation"
            className="investigation"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="panel-head">
              <div>
                <p className="section-label">Flow investigation</p>
                <h2>{selected.category}</h2>
              </div>
              <button
                className="icon-button"
                onClick={() => setSelected(null)}
                aria-label="Close investigation"
              >
                <X />
              </button>
            </div>
            <div className="investigation-body">
              <div className="investigation-score">
                <strong>
                  {selected.risk.toFixed(0)}
                  <small>/ 100 risk</small>
                </strong>
                <span className={"status " + selected.severity}>
                  {selected.severity} severity
                </span>
              </div>
              <p className="mono endpoint">
                {selected.src_ip} → {selected.dst_ip}
              </p>
              <div className="details-grid">
                <div>
                  <small>Observed</small>
                  <strong>
                    {new Date(selected.timestamp).toLocaleString()}
                  </strong>
                </div>
                <div>
                  <small>Source</small>
                  <strong>{selected.source}</strong>
                </div>
                <div>
                  <small>Attack probability</small>
                  <strong>
                    {(Number(selected.prediction.probability) * 100).toFixed(2)}
                    %
                  </strong>
                </div>
                <div>
                  <small>Anomaly percentile</small>
                  <strong>
                    {(
                      Number(selected.prediction.anomaly_percentile) * 100
                    ).toFixed(2)}
                    %
                  </strong>
                </div>
                <div>
                  <small>Temporal risk adjustment</small>
                  <strong>
                    +{selected.prediction.temporal_risk_adjustment}
                  </strong>
                </div>
                <div>
                  <small>Workflow status</small>
                  <strong>{selected.status}</strong>
                </div>
              </div>
              <h3>Why this prediction?</h3>
              <p className="muted">
                TreeSHAP contributions to the supervised attack log-odds.
                Positive values push toward attack; negative values toward
                benign. These are explanations, not causes.
              </p>
              <div className="shap">
                {selected.explanation
                  ?.sort(
                    (a, b) =>
                      Math.abs(b.contribution) - Math.abs(a.contribution),
                  )
                  .map((e) => (
                    <div key={e.feature}>
                      <div>
                        <span>{e.feature.replaceAll("_", " ")}</span>
                        <strong
                          className={
                            e.contribution > 0 ? "positive" : "negative"
                          }
                        >
                          {e.contribution > 0 ? "+" : ""}
                          {e.contribution.toFixed(3)}
                        </strong>
                      </div>
                      <div className="track">
                        <i
                          style={{
                            width:
                              Math.min(100, Math.abs(e.contribution) * 18) +
                              "%",
                            background:
                              e.contribution > 0 ? "#d98b6c" : "#6b90ce",
                          }}
                        />
                      </div>
                    </div>
                  ))}
              </div>
              <details>
                <summary>Original flow evidence</summary>
                <pre>{JSON.stringify(selected.flow, null, 2)}</pre>
              </details>
              <p className="muted mono">
                Model {selected.prediction.model_version}
              </p>
              {selected.status !== "observed" && (
                <div className="actions">
                  <button
                    className="secondary"
                    disabled={!key}
                    onClick={() => status("acknowledged")}
                  >
                    Acknowledge
                  </button>
                  <button
                    className="primary"
                    disabled={!key}
                    onClick={() => status("resolved")}
                  >
                    <Check size={15} />
                    Resolve alert
                  </button>
                </div>
              )}
              {!key && selected.status !== "observed" && (
                <p className="muted">
                  Add an operator token from the sidebar to change alert status.
                </p>
              )}
              {selected.audit?.map((a, i) => (
                <p key={i} className="muted">
                  {a.action} · {new Date(a.at).toLocaleString()}
                </p>
              ))}
            </div>
          </section>
        </div>
      )}
      {settings && (
        <div className="modal-backdrop">
          <section
            className="settings panel"
            role="dialog"
            aria-modal="true"
            aria-label="Operator access"
          >
            <div className="panel-head">
              <h2>Operator access</h2>
              <button
                className="icon-button"
                onClick={() => setSettings(false)}
                aria-label="Close settings"
              >
                <X />
              </button>
            </div>
            <div className="inset">
              <p>
                Enter the API operator token to upload sensor data and manage
                alerts. It is kept only in this tab’s memory.
              </p>
              <label>
                Bearer token
                <input
                  type="password"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  autoComplete="off"
                />
              </label>
              <button
                className="primary"
                onClick={() => {
                  setSettings(false);
                  setKey(draft);
                  setDraft("");
                }}
                disabled={!draft.trim()}
              >
                Use token
              </button>
              {key && (
                <button className="secondary" onClick={() => location.reload()}>
                  End operator session
                </button>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
function Stat({
  title,
  value,
  sub,
  icon,
  unit,
  accent,
}: {
  title: string;
  value: string;
  sub: string;
  icon: React.ReactNode;
  unit?: string;
  accent?: string;
}) {
  return (
    <section className={"stat " + (accent || "")}>
      <div>
        <span>{title}</span>
        {icon}
      </div>
      <strong>
        {value}
        <em>{unit}</em>
      </strong>
      <small>{sub}</small>
    </section>
  );
}
function UploadBox({
  onUpload,
  disabled,
}: {
  onUpload: (file: File, source: string) => void;
  disabled: boolean;
}) {
  const [source, setSource] = useState("canonical");
  return (
    <div className="upload-box">
      <div>
        <h3>Ingest a flow file</h3>
        <p>
          CSV or JSON lines • up to 5 MB / 2,000 flows • operator token required
        </p>
      </div>
      <select
        aria-label="Upload source format"
        value={source}
        onChange={(e) => setSource(e.target.value)}
      >
        <option value="canonical">Canonical flows</option>
        <option value="zeek">Zeek JSON</option>
        <option value="eve">Suricata EVE flow JSON</option>
        <option value="cic">CIC flow CSV</option>
      </select>
      <label
        className={"secondary file-button " + (disabled ? "disabled" : "")}
      >
        <Upload size={16} />
        Choose file
        <input
          type="file"
          accept=".csv,.json,.jsonl,.ndjson"
          disabled={disabled}
          onChange={(e) => {
            if (e.target.files?.[0]) onUpload(e.target.files[0], source);
            e.target.value = "";
          }}
        />
      </label>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
