import { useEffect, useRef, useState } from "react";
import { api, mediaUrl } from "../api";
import StatusBadge from "./StatusBadge";
import ThumbnailMaker from "./ThumbnailMaker";

const STEPS = [
  { key: "writing_script", label: "Script" },
  { key: "generating_voice", label: "Voice" },
  { key: "sourcing_visuals", label: "Visuals" },
  { key: "rendering", label: "Render" },
  { key: "completed", label: "Done" },
];

function stepIndex(status) {
  const i = STEPS.findIndex((s) => s.key === status);
  return i === -1 ? 0 : i;
}

export default function JobTracker({ jobId, compact = false, onDone }) {
  const [job, setJob] = useState(null);
  const [err, setErr] = useState(null);
  const doneRef = useRef(false);

  useEffect(() => {
    doneRef.current = false;
    let timer;
    async function poll() {
      try {
        const data = await api.getVideo(jobId);
        setJob(data);
        if (data.status === "completed" || data.status === "failed") {
          if (!doneRef.current) {
            doneRef.current = true;
            onDone?.(data);
          }
          return;
        }
        timer = setTimeout(poll, 1500);
      } catch (e) {
        setErr(e.message);
      }
    }
    poll();
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  if (err) return <div style={{ color: "var(--danger)", fontSize: 13 }}>Error: {err}</div>;
  if (!job) return <div style={{ color: "var(--text-faint)", fontSize: 13 }}>Loading...</div>;

  const idx = stepIndex(job.status);
  const pct = job.progress ?? 0;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: compact ? 10 : 16 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
        <div style={{ fontSize: compact ? 13 : 14, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {job.request?.title || job.request?.prompt || "Custom script"}
        </div>
        <StatusBadge status={job.status} />
      </div>

      {job.status !== "failed" && (
        <>
          <div style={{ height: 6, borderRadius: 4, background: "var(--bg-elevated)", overflow: "hidden" }}>
            <div
              style={{
                height: "100%",
                width: `${pct}%`,
                background: "var(--accent-gradient)",
                transition: "width 0.4s ease",
              }}
            />
          </div>
          {!compact && (
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              {STEPS.map((s, i) => (
                <div key={s.key} style={{ textAlign: "center", flex: 1 }}>
                  <div
                    style={{
                      width: 8,
                      height: 8,
                      margin: "0 auto 5px",
                      borderRadius: "50%",
                      background: i <= idx ? "var(--accent)" : "var(--border)",
                    }}
                  />
                  <div style={{ fontSize: 10.5, color: i <= idx ? "var(--text-dim)" : "var(--text-faint)" }}>{s.label}</div>
                </div>
              ))}
            </div>
          )}
          <div style={{ fontSize: 12, color: "var(--text-faint)" }}>{job.message}</div>
        </>
      )}

      {job.status === "failed" && (
        <div style={{ fontSize: 12.5, color: "var(--danger)", background: "rgba(248,113,113,0.08)", padding: "8px 10px", borderRadius: 8 }}>
          {job.error || "Something went wrong during rendering."}
        </div>
      )}

      {job.status === "completed" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <video
            src={mediaUrl(job.output_url)}
            poster={mediaUrl(job.thumbnail_url)}
            controls
            style={{
              width: "100%",
              maxHeight: compact ? 320 : 480,
              borderRadius: 10,
              background: "#000",
              display: "block",
              margin: "0 auto",
            }}
          />
          <div style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 12, color: "var(--text-faint)" }}>
            <span>{job.duration_seconds?.toFixed(1)}s</span>
            <span>·</span>
            <span>{job.segments?.length || 0} scenes</span>
            <a
              href={mediaUrl(job.output_url)}
              download
              style={{ marginLeft: "auto", color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}
            >
              Download MP4 ↓
            </a>
          </div>

          {job.variants && Object.keys(job.variants).length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, fontSize: 12 }}>
              <span style={{ color: "var(--text-faint)" }}>Also rendered:</span>
              {Object.entries(job.variants).map(([ar, url]) => (
                <a key={ar} href={mediaUrl(url)} download style={{ color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}>
                  {ar} ↓
                </a>
              ))}
            </div>
          )}

          {(job.subtitle_srt_url || job.subtitle_vtt_url) && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, fontSize: 12 }}>
              <span style={{ color: "var(--text-faint)" }}>Subtitles:</span>
              {job.subtitle_srt_url && <a href={mediaUrl(job.subtitle_srt_url)} download style={{ color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}>.srt ↓</a>}
              {job.subtitle_vtt_url && <a href={mediaUrl(job.subtitle_vtt_url)} download style={{ color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}>.vtt ↓</a>}
            </div>
          )}

          {!compact && <ThumbnailMaker jobId={job.id} defaultAspect={job.request?.aspect_ratio} />}

          {job.seo && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: 12, borderRadius: 10, background: "var(--bg-elevated)", border: "1px solid var(--border)" }}>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--text-dim)" }}>SEO pack</div>
              {job.seo.titles?.map((t, i) => (
                <div key={i} style={{ fontSize: 12.5 }}>{t}</div>
              ))}
              {job.seo.description && <div style={{ fontSize: 12, color: "var(--text-faint)", whiteSpace: "pre-wrap" }}>{job.seo.description}</div>}
              {job.seo.hashtags?.length > 0 && (
                <div style={{ fontSize: 11.5, color: "var(--accent)" }}>{job.seo.hashtags.join(" ")}</div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
