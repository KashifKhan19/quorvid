import { useEffect, useState } from "react";

/** Length in seconds of a picked audio/video file (read in the browser, nothing is uploaded), or null
 *  until it is known / if the browser can't read it. Used to show a per-minute price before upload. */
export function useMediaDuration(file) {
  const [info, setInfo] = useState({ file: null, seconds: null });

  useEffect(() => {
    if (!file) return undefined;
    const url = URL.createObjectURL(file);
    const media = document.createElement(file.type.startsWith("video") ? "video" : "audio");
    media.preload = "metadata";
    media.onloadedmetadata = () => setInfo({ file, seconds: Number.isFinite(media.duration) ? media.duration : null });
    media.onerror = () => setInfo({ file, seconds: null });
    media.src = url;
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return info.file === file ? info.seconds : null;
}
