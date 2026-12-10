import { useEffect, useMemo, useState } from "react";
import { api, mediaUrl } from "../api";
import Card from "./Card";
import Icon from "./Icon";
import StatusBadge from "./StatusBadge";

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

// Every job lands in the same shared store (video renders, standalone images, avatar
// videos, Script-to-Audio, and the three Audio Tools all use it) -- this is the one
// place that decides which of the three library SECTIONS a category belongs to, so
// nothing generated anywhere in the app can go untracked here.
const AUDIO_CATEGORIES = new Set(["audio", "sound_effect", "noise_removal", "voice_changer"]);
const IMAGE_CATEGORIES = new Set(["image"]);

function kindOf(job) {
  const cat = job.category || "other";
  if (AUDIO_CATEGORIES.has(cat)) return "audio";
  if (IMAGE_CATEGORIES.has(cat)) return "image";
  return "video"; // every video_type, plus shorts/translated/slideshow/avatar/other
}

const KIND_META = {
  video: { label: "Videos", icon: "film" },
  image: { label: "Images", icon: "image" },
  audio: { label: "Audio", icon: "music" },
};
const KIND_ORDER = ["video", "image", "audio"];

function jobTitle(job) {
  return job.request?.title || job.request?.prompt || job.request?.script || job.request?.text || job.request?.filename || "Untitled";
}

function MediaModal({ job, onClose }) {
  if (!job) return null;
  const isImage = kindOf(job) === "image";
  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed", inset: 0, background: "rgba(6,7,12,0.78)", backdropFilter: "blur(4px)",
        display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50, padding: 24,
      }}
    >
      <div onClick={(e) => e.stopPropagation()} style={{ maxWidth: 520, width: "100%" }}>
        {isImage ? (
          <img src={mediaUrl(job.output_url)} alt={jobTitle(job)} style={{ width: "100%", maxHeight: "78vh", borderRadius: 12, background: "#000", display: "block", objectFit: "contain" }} />
        ) : (
          <video src={mediaUrl(job.output_url)} controls autoPlay style={{ width: "100%", maxHeight: "78vh", borderRadius: 12, background: "#000", display: "block" }} />
        )}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 12 }}>
          <div style={{ fontSize: 13, color: "var(--text-dim)" }}>{jobTitle(job)}</div>
          <a href={mediaUrl(job.output_url)} download style={{ color: "var(--accent)", fontWeight: 600, fontSize: 13, textDecoration: "none" }}>
            Download ↓
          </a>
        </div>
      </div>
    </div>
  );
}

/** Two-step delete (no browser confirm() -- it is unreliable inside embedded browsers): click Delete, then confirm. */
function DeleteControl({ job, onDeleted }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const stop = (e) => e.stopPropagation();

  async function remove(e) {
    stop(e);
    setBusy(true);
    setErr(null);
    try {
      await api.deleteJob(job.id);
      onDeleted?.(job.id);
    } catch (ex) {
      setErr(ex.message);
      setBusy(false);
    }
  }

  const small = { padding: "2px 8px", fontSize: 11.5, borderRadius: 6, border: "1px solid var(--border)", background: "var(--bg-elevated)", cursor: "pointer" };
  if (err) return <span style={{ fontSize: 11, color: "var(--danger)" }} onClick={stop}>{err}</span>;
  if (!confirming)
    return (
      <button type="button" style={{ ...small, color: "var(--text-faint)" }} onClick={(e) => { stop(e); setConfirming(true); }} aria-label="Delete">
        Delete
      </button>
    );
  return (
    <span style={{ display: "inline-flex", gap: 4, alignItems: "center" }} onClick={stop}>
      <button type="button" style={{ ...small, color: "var(--danger)", borderColor: "var(--danger)" }} disabled={busy} onClick={remove}>
        {busy ? "..." : "Yes, delete"}
      </button>
      <button type="button" style={small} disabled={busy} onClick={(e) => { stop(e); setConfirming(false); }}>No</button>
    </span>
  );
}

function VisualCard({ job, onClick, onDeleted }) {
  const isImage = kindOf(job) === "image";
  const thumb = isImage ? job.output_url : job.thumbnail_url;
  return (
    <Card
      className={job.status === "completed" ? "card-hover" : undefined}
      style={{ padding: 0, overflow: "hidden", cursor: job.status === "completed" ? "pointer" : "default" }}
      onClick={() => job.status === "completed" && onClick(job)}
    >
      <div
        style={{
          aspectRatio: job.request?.aspect_ratio === "16:9" ? "16/9" : job.request?.aspect_ratio === "1:1" ? "1/1" : "9/16",
          background: thumb ? `url(${mediaUrl(thumb)}) center/cover` : "var(--bg-elevated)",
          display: "flex", alignItems: "center", justifyContent: "center", position: "relative",
        }}
      >
        {!thumb && <span style={{ color: "var(--text-faint)", fontSize: 12 }}>{isImage ? "Generating..." : "Rendering..."}</span>}
        {job.status === "completed" && !isImage && (
          <div
            style={{
              position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
              background: "rgba(0,0,0,0.15)", opacity: 0, transition: "opacity 0.15s",
            }}
            className="play-overlay"
          >
            <div style={{ width: 40, height: 40, borderRadius: "50%", background: "rgba(255,255,255,0.9)", display: "flex", alignItems: "center", justifyContent: "center" }}>▶</div>
          </div>
        )}
        {job.category && (
          <div style={{ position: "absolute", top: 8, left: 8, padding: "3px 9px", borderRadius: 999, fontSize: 10.5, fontWeight: 700, background: "rgba(0,0,0,0.55)", color: "#fff", backdropFilter: "blur(4px)" }}>
            {categoryLabel(job.category)}
          </div>
        )}
      </div>
      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 6 }}>
        <div style={{ fontSize: 12.5, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {jobTitle(job)}
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <StatusBadge status={job.status} />
          {job.duration_seconds ? <span style={{ fontSize: 11, color: "var(--text-faint)" }}>{job.duration_seconds.toFixed(0)}s</span> : null}
          <DeleteControl job={job} onDeleted={onDeleted} />
        </div>
      </div>
    </Card>
  );
}

const AUDIO_ICONS = { audio: "mic", sound_effect: "volume", noise_removal: "brush", voice_changer: "repeat" };

function AudioCard({ job, onDeleted }) {
  return (
    <Card style={{ padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <div style={{ width: 32, height: 32, borderRadius: 8, background: "var(--bg-elevated)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 15, flexShrink: 0 }}>
          <Icon name={AUDIO_ICONS[job.category] || "music"} size={16} />
        </div>
        <div style={{ fontSize: 12.5, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", flex: 1 }}>
          {jobTitle(job)}
        </div>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <StatusBadge status={job.status} />
          <span style={{ fontSize: 10.5, fontWeight: 700, color: "var(--text-faint)" }}>{categoryLabel(job.category)}</span>
        </div>
        {job.duration_seconds ? <span style={{ fontSize: 11, color: "var(--text-faint)" }}>{job.duration_seconds.toFixed(0)}s</span> : null}
        <DeleteControl job={job} onDeleted={onDeleted} />
      </div>
      {job.status === "completed" && job.output_url ? (
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <audio src={mediaUrl(job.output_url)} controls preload="none" style={{ flex: 1, height: 32 }} />
          <a href={mediaUrl(job.output_url)} download style={{ color: "var(--accent)", fontSize: 11, fontWeight: 700, textDecoration: "none" }}>↓</a>
        </div>
      ) : job.status === "failed" ? (
        <div style={{ fontSize: 11.5, color: "var(--danger)" }}>{job.error || "Failed"}</div>
      ) : (
        <div style={{ fontSize: 11.5, color: "var(--text-faint)" }}>{job.message || "Working..."}</div>
      )}
    </Card>
  );
}

function KindTab({ active, icon, label, count, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        display: "flex", alignItems: "center", gap: 7, padding: "8px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700,
        border: active ? "1.5px solid var(--accent)" : "1px solid var(--border)",
        background: active ? "rgba(124,92,255,0.12)" : "var(--bg-elevated)",
        color: active ? "var(--text)" : "var(--text-dim)",
      }}
    >
      <Icon name={icon} size={15} /> {label} <span style={{ color: "var(--text-faint)", fontWeight: 600 }}>({count})</span>
    </button>
  );
}

function CategoryPills({ jobs, category, onChange }) {
  const counts = useMemo(() => {
    const c = {};
    for (const j of jobs) c[j.category || "other"] = (c[j.category || "other"] || 0) + 1;
    return Object.entries(c).sort((a, b) => b[1] - a[1]);
  }, [jobs]);
  if (counts.length <= 1) return null;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
      <button
        type="button" onClick={() => onChange("all")}
        style={{
          padding: "5px 12px", borderRadius: 999, fontSize: 12, fontWeight: 600,
          border: category === "all" ? "1.5px solid var(--accent)" : "1px solid var(--border)",
          background: category === "all" ? "rgba(124,92,255,0.12)" : "var(--bg-elevated)",
          color: category === "all" ? "var(--text)" : "var(--text-dim)",
        }}
      >
        All ({jobs.length})
      </button>
      {counts.map(([cat, count]) => (
        <button
          key={cat} type="button" onClick={() => onChange(cat)}
          style={{
            padding: "5px 12px", borderRadius: 999, fontSize: 12, fontWeight: 600,
            border: category === cat ? "1.5px solid var(--accent)" : "1px solid var(--border)",
            background: category === cat ? "rgba(124,92,255,0.12)" : "var(--bg-elevated)",
            color: category === cat ? "var(--text)" : "var(--text-dim)",
          }}
        >
          {categoryLabel(cat)} ({count})
        </button>
      ))}
    </div>
  );
}

export default function LibraryPage() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [active, setActive] = useState(null);
  const [kind, setKind] = useState("all");
  const [category, setCategory] = useState("all");
  const [search, setSearch] = useState("");

  async function load() {
    try {
      const data = await api.listVideos(200);
      setJobs(data);
      setLoadError(null);
    } catch (e) {
      // Distinct from "genuinely zero videos yet" -- a backend that isn't running (or is
      // unreachable) previously looked identical to an empty library, which is exactly what
      // made a real outage read as "my videos are all gone" instead of "the server is down".
      setLoadError(e.message || "Could not reach the server.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    setCategory("all"); // category pills are scoped per-kind -- stale selection wouldn't apply
  }, [kind]);

  const searched = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return jobs;
    return jobs.filter((j) => jobTitle(j).toLowerCase().includes(q));
  }, [jobs, search]);

  const byKind = useMemo(() => {
    const groups = { video: [], image: [], audio: [] };
    for (const j of searched) groups[kindOf(j)].push(j);
    return groups;
  }, [searched]);

  const kindJobs = kind === "all" ? searched : byKind[kind];
  const filtered = useMemo(() => {
    if (kind === "all" || category === "all") return kindJobs;
    return kindJobs.filter((j) => (j.category || "other") === category);
  }, [kindJobs, kind, category]);

  if (loading) return <div style={{ color: "var(--text-faint)" }}>Loading library...</div>;
  if (loadError)
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--danger)" }}>
        Couldn't load the library — the backend server may not be running.
        <div style={{ fontSize: 12, color: "var(--text-faint)", marginTop: 8 }}>{loadError}</div>
      </Card>
    );
  if (jobs.length === 0)
    return (
      <Card style={{ textAlign: "center", padding: 60, color: "var(--text-faint)" }}>
        Nothing here yet — everything you generate anywhere in the app (videos, images, audio) shows up here automatically.
      </Card>
    );

  function handleDeleted(id) {
    setJobs((prev) => prev.filter((j) => j.id !== id));
    setActive((cur) => (cur && cur.id === id ? null : cur));
  }

  function renderGrid(list) {
    if (list.length === 0) return <div style={{ color: "var(--text-faint)", fontSize: 12.5, padding: "4px 2px" }}>Nothing here yet.</div>;
    const audioList = list.filter((j) => kindOf(j) === "audio");
    const visualList = list.filter((j) => kindOf(j) !== "audio");
    return (
      <>
        {visualList.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 16, marginBottom: audioList.length > 0 ? 16 : 0 }}>
            {visualList.map((job) => <VisualCard key={job.id} job={job} onClick={setActive} onDeleted={handleDeleted} />)}
          </div>
        )}
        {audioList.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 14 }}>
            {audioList.map((job) => <AudioCard key={job.id} job={job} onDeleted={handleDeleted} />)}
          </div>
        )}
      </>
    );
  }

  return (
    <>
      <div style={{ display: "flex", flexDirection: "column", gap: 14, marginBottom: 20 }}>
        <input type="text" placeholder="Search by title..." value={search} onChange={(e) => setSearch(e.target.value)} style={{ maxWidth: 320 }} />
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <KindTab active={kind === "all"} icon="layers" label="All" count={searched.length} onClick={() => setKind("all")} />
          {KIND_ORDER.map((k) => (
            <KindTab key={k} active={kind === k} icon={KIND_META[k].icon} label={KIND_META[k].label} count={byKind[k].length} onClick={() => setKind(k)} />
          ))}
        </div>
        {kind !== "all" && <CategoryPills jobs={byKind[kind]} category={category} onChange={setCategory} />}
      </div>

      {kind === "all" ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
          {KIND_ORDER.map((k) => (
            <div key={k}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                <span style={{ display: "flex", color: "var(--accent)" }}><Icon name={KIND_META[k].icon} size={17} /></span>
                <span style={{ fontSize: 14, fontWeight: 700 }}>{KIND_META[k].label}</span>
                <span style={{ fontSize: 12, color: "var(--text-faint)" }}>({byKind[k].length})</span>
              </div>
              {renderGrid(byKind[k])}
            </div>
          ))}
        </div>
      ) : (
        renderGrid(filtered)
      )}

      <MediaModal job={active} onClose={() => setActive(null)} />
    </>
  );
}
