// Small stroke-icon set (24x24, lucide-style) so the nav/dashboard don't depend on emoji
// or an icon package. Each entry is a list of SVG path/shape specs.
const ICONS = {
  dashboard: [["rect", { x: 3, y: 3, width: 7, height: 9, rx: 1.5 }], ["rect", { x: 14, y: 3, width: 7, height: 5, rx: 1.5 }], ["rect", { x: 14, y: 12, width: 7, height: 9, rx: 1.5 }], ["rect", { x: 3, y: 16, width: 7, height: 5, rx: 1.5 }]],
  sparkles: [["path", { d: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z" }], ["path", { d: "M19 3v4M17 5h4M5 17v4M3 19h4" }]],
  slideshow: [["rect", { x: 3, y: 5, width: 18, height: 14, rx: 2 }], ["circle", { cx: 8.5, cy: 10, r: 1.5 }], ["path", { d: "M21 15l-5-5L5 19" }]],
  layers: [["path", { d: "M12 2l9 5-9 5-9-5 9-5z" }], ["path", { d: "M3 12l9 5 9-5M3 17l9 5 9-5" }]],
  film: [["rect", { x: 2, y: 3, width: 20, height: 18, rx: 2 }], ["path", { d: "M7 3v18M17 3v18M2 12h20M2 7.5h5M2 16.5h5M17 7.5h5M17 16.5h5" }]],
  translate: [["path", { d: "M5 8l6 6M4 14l6-6 2-3M2 5h12M7 2h1M22 22l-5-10-5 10M14 18h6" }]],
  mic: [["path", { d: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z" }], ["path", { d: "M19 10v2a7 7 0 0 1-14 0v-2M12 19v3" }]],
  image: [["rect", { x: 3, y: 3, width: 18, height: 18, rx: 2 }], ["circle", { cx: 9, cy: 9, r: 2 }], ["path", { d: "M21 15l-3.1-3.1a2 2 0 0 0-2.8 0L6 21" }]],
  user: [["circle", { cx: 12, cy: 8, r: 4 }], ["path", { d: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" }]],
  smile: [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01" }]],
  book: [["path", { d: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20" }], ["path", { d: "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" }]],
  waveform: [["path", { d: "M2 10v3M6 6v11M10 3v18M14 8v7M18 5v13M22 10v3" }]],
  sliders: [["path", { d: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" }]],
  palette: [["path", { d: "M12 22a10 10 0 1 1 0-20 10 10 0 0 1 10 10c0 2.2-1.8 3-4 3h-1.5a2 2 0 0 0-1.4 3.4A2 2 0 0 1 14 22z" }], ["circle", { cx: 13.5, cy: 6.5, r: 0.8 }], ["circle", { cx: 17.5, cy: 10.5, r: 0.8 }], ["circle", { cx: 8.5, cy: 7.5, r: 0.8 }], ["circle", { cx: 6.5, cy: 12.5, r: 0.8 }]],
  folder: [["path", { d: "M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" }]],
  card: [["rect", { x: 2, y: 5, width: 20, height: 14, rx: 2 }], ["path", { d: "M2 10h20" }]],
  gift: [["rect", { x: 3, y: 8, width: 18, height: 4, rx: 1 }], ["path", { d: "M12 8v13M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7M7.5 8a2.5 2.5 0 0 1 0-5C11 3 12 8 12 8s1-5 4.5-5a2.5 2.5 0 0 1 0 5" }]],
  shield: [["path", { d: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" }]],
  help: [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3" }], ["path", { d: "M12 17h.01" }]],
  volume: [["polygon", { points: "11 5 6 9 2 9 2 15 6 15 11 19 11 5" }], ["path", { d: "M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14" }]],
  repeat: [["path", { d: "M17 1l4 4-4 4" }], ["path", { d: "M3 11V9a4 4 0 0 1 4-4h14" }], ["path", { d: "M7 23l-4-4 4-4" }], ["path", { d: "M21 13v2a4 4 0 0 1-4 4H3" }]],
  upload: [["path", { d: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" }], ["path", { d: "M17 8l-5-5-5 5" }], ["path", { d: "M12 3v12" }]],
  edit: [["path", { d: "M12 20h9" }], ["path", { d: "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" }]],
  music: [["path", { d: "M9 18V5l12-2v13" }], ["circle", { cx: 6, cy: 18, r: 3 }], ["circle", { cx: 18, cy: 16, r: 3 }]],
  brush: [["path", { d: "M9.06 11.9l8.07-8.06a2.85 2.85 0 1 1 4.03 4.03l-8.06 8.08" }], ["path", { d: "M7.07 14.94c-1.66 0-3 1.35-3 3.02 0 1.33-2.5 1.52-2 2.02 1.08 1.1 2.49 2.02 4 2.02 2.2 0 4-1.8 4-4.04a3.01 3.01 0 0 0-3-3.02z" }]],
  video: [["rect", { x: 2, y: 6, width: 14, height: 12, rx: 2 }], ["path", { d: "M22 8l-6 4 6 4V8z" }]],
  menu: [["path", { d: "M3 6h18M3 12h18M3 18h18" }]],
  close: [["path", { d: "M18 6L6 18M6 6l12 12" }]],
  chevron: [["path", { d: "M6 9l6 6 6-6" }]],
  plus: [["path", { d: "M12 5v14M5 12h14" }]],
  check: [["path", { d: "M20 6L9 17l-5-5" }]],
  zap: [["path", { d: "M13 2L3 14h9l-1 8 10-12h-9l1-8z" }]],
  clock: [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M12 6v6l4 2" }]],
  trending: [["path", { d: "M22 7l-8.5 8.5-5-5L2 17" }], ["path", { d: "M16 7h6v6" }]],
  plug: [["path", { d: "M12 22v-5M9 8V2M15 8V2M18 8v5a6 6 0 0 1-12 0V8z" }]],
  arrow: [["path", { d: "M5 12h14M12 5l7 7-7 7" }]],
};

export default function Icon({ name, size = 18, stroke = 1.8, style }) {
  const shapes = ICONS[name] || [];
  return (
    <svg
      width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0, ...style }}
      aria-hidden="true"
    >
      {shapes.map(([tag, props], i) => {
        const Tag = tag;
        return <Tag key={i} {...props} />;
      })}
    </svg>
  );
}
