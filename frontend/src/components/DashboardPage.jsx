import { useEffect, useState } from "react";
import { api } from "../api";
import Card from "./Card";
import Icon from "./Icon";

const QUICK_ACTIONS = [
  { key: "create", label: "Create a video", desc: "Topic or script to finished video", icon: "sparkles", color: "#7c5cff" },
  { key: "slideshow", label: "Slideshow", desc: "Turn photos into a video", icon: "slideshow", color: "#ff5c9e" },
  { key: "image", label: "Generate images", desc: "From a text prompt", icon: "image", color: "#38bdf8" },
  { key: "avatar", label: "Avatar video", desc: "A presenter reads your script", icon: "user", color: "#34d399" },
  { key: "audio", label: "Script to audio", desc: "Natural narration only", icon: "mic", color: "#fbbf24" },
  { key: "translate", label: "Translate a video", desc: "Dub into another language", icon: "translate", color: "#a78bfa" },
];

function Tinted({ icon, color, size = 38 }) {
  return (
    <div
      style={{
        width: size, height: size, borderRadius: 11, display: "flex", alignItems: "center", justifyContent: "center",
        flexShrink: 0, background: `${color}22`, color,
      }}
    >
      <Icon name={icon} size={Math.round(size * 0.5)} />
    </div>
  );
}

function StatCard({ icon, color, label, value, sub, children }) {
  return (
    <Card style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <span style={{ fontSize: 13, color: "var(--text-dim)", fontWeight: 550 }}>{label}</span>
        <Tinted icon={icon} color={color} size={34} />
      </div>
      <div style={{ fontSize: 30, fontWeight: 800, letterSpacing: "-0.03em", lineHeight: 1 }}>{value}</div>
      {children}
      {sub && <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{sub}</div>}
    </Card>
  );
}

function formatDuration(totalSeconds) {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.round((totalSeconds % 3600) / 60);
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

const CATEGORY_LABELS = {
  explainer: "Explainer", history: "History", story: "Story", motivational: "Motivational",
  listicle: "Listicle", news: "News", cartoon: "Cartoon", movie_explainer: "Movie Explainer",
  game_lore: "Game Lore", custom: "Custom", shorts: "Shorts", translated: "Translated",
  slideshow: "Slideshow", avatar: "Avatar", lip_sync: "Lip Sync", image: "Image", audio: "Script to Audio",
  sound_effect: "Sound Effect", noise_removal: "Noise Removal", voice_changer: "Voice Changer",
  other: "Other",
};
function categoryLabel(cat) {
  return CATEGORY_LABELS[cat] || cat.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function CategoryBar({ category, count, max }) {
  const pct = max > 0 ? Math.max(4, (count / max) * 100) : 0;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
      <div style={{ width: 118, fontSize: 12.5, color: "var(--text-dim)", flexShrink: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
        {categoryLabel(category)}
      </div>
      <div style={{ flex: 1, height: 8, borderRadius: 6, background: "var(--bg-elevated)", overflow: "hidden" }}>
        <div style={{ width: `${pct}%`, height: "100%", background: "var(--accent-gradient)", borderRadius: 6, transition: "width 0.6s var(--ease)" }} />
      </div>
      <div style={{ width: 30, fontSize: 12.5, fontWeight: 650, textAlign: "right" }}>{count}</div>
    </div>
  );
}

function ActivityChart({ days }) {
  const max = Math.max(1, ...days.map((d) => d.count));
  const total = days.reduce((s, d) => s + d.count, 0);
  if (total === 0) {
    return (
      <div style={{ height: 172, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 10, color: "var(--text-faint)", textAlign: "center" }}>
        <Icon name="trending" size={30} stroke={1.5} />
        <div style={{ fontSize: 13 }}>No activity in the last 14 days.<br />Create something and it'll show up here.</div>
      </div>
    );
  }
  return (
    <div>
      <div style={{ position: "relative", height: 150, display: "flex", alignItems: "flex-end", gap: 6, paddingBottom: 22 }}>
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            style={{
              position: "absolute", left: 0, right: 0, bottom: 22 + (i * 128) / 3, borderTop: "1px dashed var(--border-soft)",
            }}
          />
        ))}
        {days.map((d, i) => (
          <div key={d.date} style={{ flex: 1, height: "100%", display: "flex", flexDirection: "column", justifyContent: "flex-end", alignItems: "center", position: "relative", zIndex: 1 }}>
            <div
              title={`${d.date}: ${d.count} ${d.count === 1 ? "job" : "jobs"}`}
              style={{
                width: "100%", maxWidth: 26, minHeight: 3, height: `${(d.count / max) * 100}%`,
                borderRadius: "6px 6px 2px 2px", background: d.count > 0 ? "var(--accent-gradient)" : "var(--border-soft)",
                opacity: d.count > 0 ? 1 : 0.7,
              }}
            />
            <div style={{ position: "absolute", bottom: -20, fontSize: 10, color: "var(--text-faint)", whiteSpace: "nowrap" }}>
              {i % 2 === 0 ? d.date.slice(5) : ""}
            </div>
          </div>
        ))}
      </div>
      <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 6 }}>{total} jobs in the last 14 days</div>
    </div>
  );
}

function Hero({ onNavigate, total }) {
  return (
    <div className="hero">
      <h2>{total > 0 ? "Welcome back" : "Welcome to Quorvid"}</h2>
      <p>
        {total > 0
          ? "Pick up where you left off or start something new — script to finished video in a few clicks."
          : "Make your first video in minutes: give it a topic, pick a style, and Quorvid writes, narrates and edits it for you."}
      </p>
      <div style={{ display: "flex", gap: 10, marginTop: 20, flexWrap: "wrap" }}>
        <button className="btn btn-primary" style={{ padding: "11px 20px" }} onClick={() => onNavigate("create")}>
          <Icon name="sparkles" size={17} /> Create a video
        </button>
        <button className="btn" style={{ padding: "11px 20px" }} onClick={() => onNavigate("library")}>
          <Icon name="folder" size={17} /> Open library
        </button>
      </div>
    </div>
  );
}

export default function DashboardPage({ onNavigate = () => {}, disabled = [] }) {
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.stats().then(setStats).catch((e) => setError(e.message));
    const t = setInterval(() => api.stats().then(setStats).catch(() => {}), 10000);
    return () => clearInterval(t);
  }, []);

  if (error) return <Card style={{ textAlign: "center", padding: 60, color: "var(--danger)" }}>Couldn't load stats. {error}</Card>;
  if (!stats) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div className="skeleton" style={{ height: 150, borderRadius: 20 }} />
        <div className="kpi-grid">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 112, borderRadius: 16 }} />)}</div>
      </div>
    );
  }

  const maxCategory = Math.max(1, ...stats.by_category.map((c) => c.count));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
      <Hero onNavigate={onNavigate} total={stats.total} />

      <section>
        <div className="section-title">Start something</div>
        <div className="quick-grid">
          {QUICK_ACTIONS.filter((a) => !(a.key === "avatar" && disabled.includes("avatar"))).map((a) => (
            <button key={a.key} className="quick-tile" onClick={() => onNavigate(a.key)}>
              <Tinted icon={a.icon} color={a.color} size={44} />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 14, fontWeight: 650 }}>{a.label}</div>
                <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 1 }}>{a.desc}</div>
              </div>
            </button>
          ))}
        </div>
      </section>

      {stats.total === 0 ? (
        <Card style={{ textAlign: "center", padding: 44, color: "var(--text-faint)" }}>
          <div style={{ marginBottom: 12, color: "var(--accent-hover)", display: "flex", justifyContent: "center" }}>
            <Icon name="trending" size={34} stroke={1.5} />
          </div>
          Your stats will appear here once you've made something.
        </Card>
      ) : (
        <>
          <section>
            <div className="section-title">Overview</div>
            <div className="kpi-grid" style={{ marginBottom: 14 }}>
              <StatCard icon="layers" color="#7c5cff" label="Total generated" value={stats.total} />
              <StatCard icon="film" color="#ff5c9e" label="Videos" value={stats.by_kind.video} />
              <StatCard icon="image" color="#38bdf8" label="Images" value={stats.by_kind.image} />
              <StatCard icon="mic" color="#fbbf24" label="Audio" value={stats.by_kind.audio} />
            </div>
            <div className="grid-3">
              <StatCard
                icon="check" color="#34d399" label="Success rate"
                value={stats.success_rate != null ? `${stats.success_rate}%` : "—"}
                sub={`${stats.completed} completed · ${stats.failed} failed`}
              >
                {stats.success_rate != null && (
                  <div style={{ height: 6, borderRadius: 4, background: "var(--bg-elevated)", overflow: "hidden" }}>
                    <div style={{ width: `${stats.success_rate}%`, height: "100%", background: "var(--success)", borderRadius: 4 }} />
                  </div>
                )}
              </StatCard>
              <StatCard icon="clock" color="#a78bfa" label="Total output" value={formatDuration(stats.total_output_seconds)} sub="combined finished duration" />
              <StatCard
                icon="zap" color="#fbbf24" label="Editing time saved"
                value={formatDuration(stats.estimated_editing_minutes_saved * 60)}
                sub="rough estimate, ~12 min of manual editing per minute of video"
              />
            </div>
          </section>

          <div className="grid-2">
            <Card>
              <div style={{ fontSize: 14.5, fontWeight: 700, marginBottom: 16 }}>By category</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {stats.by_category.map((c) => (
                  <CategoryBar key={c.category} category={c.category} count={c.count} max={maxCategory} />
                ))}
              </div>
            </Card>

            <Card>
              <div style={{ fontSize: 14.5, fontWeight: 700, marginBottom: 16 }}>Activity, last 14 days</div>
              <ActivityChart days={stats.activity_last_14_days} />
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
