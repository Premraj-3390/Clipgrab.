const $ = id => document.getElementById(id);
let media = "video", quality = "best", format = "mkv", audioFormat = "original";
let current = "", resolutions = [], polling = false, pollToken = 0;

function message(text = "") {
  $("msg").textContent = text;
  $("msg").hidden = !text;
}

function chips(container, items, selected, choose) {
  const parent = $(container);
  parent.replaceChildren();
  for (const item of items) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chip";
    button.textContent = item.label;
    button.setAttribute("aria-pressed", String(item.value === selected));
    button.addEventListener("click", () => {
      choose(item.value);
      render();
      const match = [...parent.children].find(el => el.textContent === item.label);
      match?.focus();
    });
    parent.append(button);
  }
}

function render() {
  $("video").setAttribute("aria-pressed", String(media === "video"));
  $("audio").setAttribute("aria-pressed", String(media === "audio"));
  $("quality-label").textContent = media === "video" ? "Video quality" : "Audio quality";
  $("format-label").textContent = "File format";
  if (media === "video") {
    chips("chips", [{value:"best", label:"Best available"}, ...resolutions.map(h => ({
      value:h, label:h === 2160 ? "4K · 2160p" : h === 4320 ? "8K · 4320p" : h+"p"
    }))], quality, v => quality = v);
    chips("formats", [{value:"mkv", label:"MKV"}, {value:"mp4", label:"MP4"}], format, v => format = v);
    $("quality-hint").textContent = format === "mkv"
      ? "MKV preserves the best available video and audio streams without re-encoding."
      : "MP4 prefers broadly compatible streams. Available quality may be lower than MKV.";
  } else {
    const original = audioFormat === "original";
    chips("chips", original ? [{value:"best", label:"Best available"}] :
      [128,192,256,320].map(v => ({value:v, label:v+" kbps"})),
      original ? "best" : quality, v => quality = v);
    chips("formats", [{value:"original", label:"Original audio"}, {value:"mp3", label:"MP3"}],
      audioFormat, v => { audioFormat = v; quality = v === "mp3" ? 320 : "best"; });
    $("quality-hint").textContent = original
      ? "Keeps the source audio format and avoids conversion."
      : "MP3 is converted from the best available source. Higher bitrates cannot restore lost detail.";
  }
}

function setMedia(next) {
  if (media === next) return;
  media = next;
  quality = media === "video" || audioFormat === "original" ? "best" : 320;
  render();
}

$("video").onclick = () => setMedia("video");
$("audio").onclick = () => setMedia("audio");
$("paste").onclick = async () => {
  try {
    const text = await navigator.clipboard.readText();
    $("url").value = text.trim();
    $("url").focus();
    message();
  } catch {
    $("url").focus();
    message("Clipboard access is unavailable. Paste your link directly into the field.");
  }
};

async function post(path, body) {
  const response = await fetch(path, {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

function resetProgress() {
  pollToken++;
  $("prog").hidden = true;
  $("done").hidden = true;
  $("fill").classList.remove("busy");
  $("fill").style.width = "0%";
  $("speed").textContent = "";
}

function lockControls(locked) {
  polling = locked;
  $("fetch").disabled = locked;
  $("url").disabled = locked;
  $("paste").disabled = locked;
  $("dl").disabled = locked;
  document.querySelectorAll(".seg button, .chips button").forEach(b => b.disabled = locked);
}

$("form").onsubmit = async e => {
  e.preventDefault();
  if (polling) return;
  message();
  resetProgress();
  $("card").hidden = true;
  const url = $("url").value.trim();
  $("fetch").disabled = true;
  $("fetch").textContent = "Finding…";
  try {
    const data = await post("/api/info", {url});
    current = url;
    resolutions = data.resolutions || [];
    $("thumb").hidden = !data.thumbnail;
    if (data.thumbnail) $("thumb").src = data.thumbnail;
    else $("thumb").removeAttribute("src");
    $("title").textContent = data.title || "Untitled video";
    $("sub").textContent = [data.channel, data.duration, data.max_height && "Up to "+data.max_height+"p"].filter(Boolean).join(" · ");
    media = "video";
    quality = "best";
    format = "mkv";
    audioFormat = "original";
    render();
    $("card").hidden = false;
  } catch (err) {
    message(err.message || "Could not find this video.");
  } finally {
    $("fetch").disabled = false;
    $("fetch").textContent = "Find video →";
  }
};

$("dl").onclick = async () => {
  if (polling || !current) return;
  message();
  resetProgress();
  lockControls(true);
  $("prog").hidden = false;
  $("phase").textContent = "Starting…";
  try {
    const data = await post("/api/download", {
      url:current, kind:media, height:media === "video" ? quality : "best",
      format:media === "video" ? format : audioFormat,
      abr:media === "audio" && audioFormat === "mp3" ? quality : 320
    });
    poll(data.id, pollToken);
  } catch (err) {
    message(err.message || "Could not start the download.");
    resetProgress();
    lockControls(false);
  }
};

async function poll(id, token) {
  let failures = 0;
  while (token === pollToken) {
    await new Promise(resolve => setTimeout(resolve, 900));
    try {
      const response = await fetch("/api/progress/"+id);
      if (response.status === 404) throw new Error("expired");
      if (!response.ok) throw new Error("temporary");
      const data = await response.json();
      failures = 0;
      const fill = $("fill");
      fill.classList.toggle("busy", data.status === "starting" || data.status === "processing");
      if (data.status === "downloading") {
        const percent = Math.max(0, Math.min(100, Number(data.percent) || 0));
        fill.style.width = percent+"%";
        $("phase").textContent = "Downloading · "+Math.round(percent)+"%";
        $("speed").textContent = [data.speed, data.eta && "ETA "+data.eta].filter(Boolean).join(" · ");
      } else if (data.status === "processing") {
        $("phase").textContent = "Preparing your file…";
        $("speed").textContent = "";
      } else if (data.status === "done") {
        fill.classList.remove("busy");
        fill.style.width = "100%";
        $("phase").textContent = "Ready to save";
        $("speed").textContent = "";
        $("done").href = "/api/file/"+id;
        $("done").hidden = false;
        lockControls(false);
        return;
      } else if (data.status === "error") {
        message(data.error || "Download failed.");
        resetProgress();
        lockControls(false);
        return;
      }
    } catch (err) {
      failures++;
      if (err.message === "expired" || failures >= 8) {
        message("The download session is no longer available. Please try again.");
        resetProgress();
        lockControls(false);
        return;
      }
    }
  }
}
