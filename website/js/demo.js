/* How-it-works player: pick the voice (English / Hindi) and the subtitle language. Works without any account or cookie. */
(function () {
  var video = document.getElementById("demo-video");
  if (!video) return;
  var base = "/assets/video/";
  var LANGS = [
    ["en", "English"], ["hi", "हिन्दी"], ["ur", "اردو"], ["ar", "العربية"],
    ["es", "Español"], ["fr", "Français"], ["pt", "Português"], ["id", "Bahasa Indonesia"]
  ];
  var voice = "en";
  var subs = "off";
  var voiceButtons = document.querySelectorAll("[data-voice]");
  var select = document.getElementById("demo-subs");

  function applySubs() {
    for (var i = 0; i < video.textTracks.length; i++) {
      var t = video.textTracks[i];
      t.mode = t.language === subs ? "showing" : "disabled";
    }
  }

  function setVoice(next, keepTime) {
    var t = keepTime ? video.currentTime : 0;
    var wasPlaying = !video.paused;
    voice = next;
    video.pause();
    video.src = base + "quorvid-explainer-" + voice + ".mp4";
    var old = video.querySelectorAll("track");
    for (var i = 0; i < old.length; i++) video.removeChild(old[i]);
    LANGS.forEach(function (l) {
      var tr = document.createElement("track");
      tr.kind = "subtitles";
      tr.srclang = l[0];
      tr.label = l[1];
      tr.src = base + "sub-" + voice + "-" + l[0] + ".vtt";
      video.appendChild(tr);
    });
    video.addEventListener("loadedmetadata", function once() {
      video.removeEventListener("loadedmetadata", once);
      applySubs();
      if (keepTime && t > 0 && t < video.duration) video.currentTime = Math.min(t, video.duration - 0.1);
      if (wasPlaying) video.play();
    });
    video.load();
    voiceButtons.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-voice") === voice)); });
  }

  voiceButtons.forEach(function (b) {
    b.addEventListener("click", function () { setVoice(b.getAttribute("data-voice"), true); });
  });
  if (select) {
    select.addEventListener("change", function () { subs = select.value; applySubs(); });
  }
  setVoice("en", false);
})();
