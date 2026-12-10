import { useEffect, useState } from "react";
import { api } from "../api";
import Card from "./Card";
import Icon from "./Icon";

// Plain-language user manual. Kept as data so adding a feature or an FAQ is a one-line change.
// Prices are deliberately NOT hardcoded here -- they're admin-editable, so the "Credits"
// section renders the live price list from the server instead.

const QUICK_START = [
  ["Pick what to make", "Use the sidebar. Most people start with Create video — type a topic or paste your own script."],
  ["Choose the look", "Pick a voice, caption style, background music and the shape of the video (vertical for Shorts/Reels, widescreen for YouTube, square for Instagram)."],
  ["Hit Generate", "Your video is built in the background — you can leave the page or start something else. Progress shows live."],
  ["Download or share", "When it's done, play it right there, download it, or find it later in your Library."],
];

const FEATURES = [
  ["sparkles", "Create video", "Turn a topic or a finished script into a narrated video with captions, background music and matching visuals. Choose a style template, add a Brand Kit to apply your logo and look, and optionally generate a title, description and tags for posting."],
  ["slideshow", "Slideshow", "Upload your own photos and get a polished, music-backed video — good for recaps, listings and portfolios."],
  ["layers", "Mass Produce", "Queue up to 50 videos at once from a list of topics (one per line) or a set of scripts separated by a line of ---. Great for filling a content calendar."],
  ["film", "Shorts from Video", "Upload a long video (or reuse one from your Library) and we find the most engaging moments and cut them into vertical, captioned shorts. You choose how many and how long."],
  ["translate", "Translate", "Dub a video into another language — the script is translated and re-voiced, with captions to match."],
  ["image", "Image Generator", "Create images from a text prompt, one at a time or in bulk (one prompt per line)."],
  ["user", "Avatar Video", "Pick a presenter photo and a voice; the presenter reads your script on camera."],
  ["mic", "Script to Audio", "Natural narration from any script — audio only, no video."],
  ["book", "Voice Library", "Browse and preview voices before you use them in a video."],
  ["waveform", "Clone Voice", "Create a custom voice from a few clear audio samples (or record straight from your microphone). Only clone a voice you own or have permission to use."],
  ["sliders", "Audio Tools", "Generate sound effects from a description, remove background noise from a recording, or convert a recording into a different voice."],
  ["palette", "Brand Kits", "Save your logo, voice and style once and apply them to any video in a click."],
  ["folder", "Library", "Everything you've made, in one place — filter by type, play, download, or delete."],
];

const FAQ = [
  ["How long does a video take?", "It depends on length and how busy we are — a short video is usually a few minutes, longer ones take more. You'll see live progress, and you can leave the page; the result will be in your Library."],
  ["What happens if a generation fails?", "You're not charged for it. Credits are returned to your balance automatically the moment a job fails, and the refund appears in your credit history on the Buy credits page."],
  ["Can I use Quorvid from Claude or another AI assistant?", "Yes. Open Connect to Claude in the menu, create a key with a daily spending limit, and follow the steps to add the connector to Claude Desktop or Claude Code. Then you can ask for videos in plain words. A key cannot buy credits, delete anything or create more keys, and you can revoke it any time."],
  ["Can I get a refund?", "Yes. An unused credit pack can be refunded in full within 14 days: open Buy credits, find it under Your purchases, and press Request refund. Credits you've already used, and free credits, can't be refunded. If you think you have a special case, email us."],
  ["How do I delete my videos or my account?", "Open the Library and press Delete under any item — it's removed from your Library and from our storage. To close your account and delete everything, email us from your account address and we'll do it within 30 days."],
  ["Do credits expire?", "No expiry is applied by us. Credits you buy stay on your account until you use them."],
  ["Can I use the videos commercially?", "You own what you create, subject to our Terms. Make sure you have the rights to anything you upload (photos, videos, voice samples) and don't use someone's voice or likeness without permission."],
  ["Something didn't turn out how I wanted — can I redo it?", "Yes — change the topic, script, voice or style and generate again. Each new generation uses credits as normal."],
  ["How do I delete my data?", "You can delete any item from your Library at any time. To delete your whole account and its data, contact support."],
];

function Section({ title, children, style }) {
  return (
    <section style={{ marginBottom: 28, ...style }}>
      <h2 style={{ fontSize: 17, margin: "0 0 12px", letterSpacing: "-0.01em" }}>{title}</h2>
      {children}
    </section>
  );
}

function Disclosure({ summary, children, icon }) {
  return (
    <details
      style={{
        border: "1px solid var(--border-soft)", borderRadius: 12, background: "var(--bg-elevated)",
        padding: "0 16px", marginBottom: 8,
      }}
    >
      <summary
        style={{
          cursor: "pointer", padding: "13px 0", fontWeight: 600, fontSize: 14.5, listStyle: "none",
          display: "flex", alignItems: "center", gap: 10,
        }}
      >
        {icon && <span style={{ color: "var(--accent)", display: "flex" }}><Icon name={icon} size={17} /></span>}
        <span style={{ flex: 1 }}>{summary}</span>
        <span style={{ color: "var(--text-faint)", display: "flex" }}><Icon name="chevron" size={16} /></span>
      </summary>
      <div style={{ color: "var(--text-dim)", fontSize: 14, lineHeight: 1.6, padding: "0 0 14px" }}>{children}</div>
    </details>
  );
}

export default function HelpPage({ supportEmail }) {
  const [costs, setCosts] = useState(null);

  useEffect(() => {
    api.billingCosts().then(setCosts).catch(() => {});
  }, []);

  const priced = costs?.charged && costs.items?.length > 0;

  return (
    <div style={{ maxWidth: 860 }}>
      <Section title="Get started in four steps">
        <div className="help-steps">
          {QUICK_START.map(([title, body], i) => (
            <Card key={title} style={{ padding: 16 }}>
              <div
                style={{
                  width: 26, height: 26, borderRadius: "50%", background: "var(--accent-gradient)", color: "#fff",
                  display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700, marginBottom: 10,
                }}
              >
                {i + 1}
              </div>
              <div style={{ fontWeight: 600, fontSize: 14.5, marginBottom: 4 }}>{title}</div>
              <div style={{ color: "var(--text-dim)", fontSize: 13.5, lineHeight: 1.55 }}>{body}</div>
            </Card>
          ))}
        </div>
      </Section>

      <Section title="What each tool does">
        {FEATURES.map(([icon, name, body]) => (
          <Disclosure key={name} summary={name} icon={icon}>{body}</Disclosure>
        ))}
      </Section>

      <Section title="Credits">
        <p style={{ color: "var(--text-dim)", fontSize: 14, lineHeight: 1.6, margin: "0 0 12px" }}>
          Each generation costs credits based on its length and options (a standard voice is cheapest, a premium voice or AI images add to the price), shown under the Generate button before you click it. Every account also gets free credits each day for the tools that cost us nothing (Basic videos, slideshows, Standard-voice audio, shorts). Top up any
          time from <strong style={{ color: "var(--text)" }}>Buy credits</strong>. If a generation fails, the credits come
          straight back. Invite friends from <strong style={{ color: "var(--text)" }}>Refer a friend</strong> to earn more.
        </p>
        {priced && (
          <Card style={{ padding: 0, overflow: "hidden" }}>
            {costs.items.map((it, i) => (
              <div
                key={it.key}
                style={{
                  display: "flex", justifyContent: "space-between", gap: 12, padding: "11px 16px", fontSize: 14,
                  borderTop: i === 0 ? "none" : "1px solid var(--border-soft)",
                }}
              >
                <span>{it.label}</span>
                <span style={{ color: "var(--text-dim)", whiteSpace: "nowrap" }}>
                  {it.cost} credit{it.cost === 1 ? "" : "s"}
                </span>
              </div>
            ))}
          </Card>
        )}
      </Section>

      <Section title="Tips for better results">
        <ul style={{ color: "var(--text-dim)", fontSize: 14, lineHeight: 1.7, margin: 0, paddingLeft: 20 }}>
          <li>Be specific with topics — “5 mistakes new runners make” beats “running”.</li>
          <li>Writing your own script gives you the most control; keep sentences short and conversational.</li>
          <li>Match the shape to the platform: vertical for Shorts/Reels/TikTok, widescreen for YouTube.</li>
          <li>For voice cloning, use clean recordings with no background noise or music.</li>
          <li>Save a Brand Kit once so every video comes out consistent.</li>
        </ul>
      </Section>

      <Section title="Frequently asked questions">
        {FAQ.map(([q, a]) => (
          <Disclosure key={q} summary={q}>{a}</Disclosure>
        ))}
      </Section>

      {supportEmail && (
        <Card style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
          <span style={{ color: "var(--accent)", display: "flex" }}><Icon name="help" size={22} /></span>
          <div style={{ flex: 1, minWidth: 200 }}>
            <div style={{ fontWeight: 600, fontSize: 14.5 }}>Still stuck?</div>
            <div style={{ color: "var(--text-dim)", fontSize: 13.5 }}>
              Email us and we'll help — include what you were trying to do and any message you saw.
            </div>
          </div>
          <a className="btn btn-primary" href={`mailto:${supportEmail}`} style={{ textDecoration: "none" }}>
            {supportEmail}
          </a>
        </Card>
      )}
    </div>
  );
}
