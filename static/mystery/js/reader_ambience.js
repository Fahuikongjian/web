const ambienceTrack = document.querySelector("[data-ambience-track]");
const ambienceToggle = document.querySelector("[data-ambience-toggle]");
const ambienceState = document.querySelector("[data-ambience-state]");
const ambienceStatus = document.querySelector("[data-ambience-status]");

function updateAmbienceState() {
  const enabled = !ambienceTrack.paused;
  ambienceToggle.setAttribute("aria-pressed", String(enabled));
  ambienceState.textContent = enabled ? "开" : "关";
}

ambienceTrack.addEventListener("play", updateAmbienceState);
ambienceTrack.addEventListener("pause", updateAmbienceState);
ambienceToggle.addEventListener("click", async () => {
  ambienceStatus.textContent = "";
  if (!ambienceTrack.paused) {
    ambienceTrack.pause();
    return;
  }
  if (ambienceTrack.error) {
    ambienceTrack.load();
  }
  try {
    await ambienceTrack.play();
  } catch (error) {
    if (error.name !== "AbortError") {
      ambienceStatus.textContent = "环境音暂时无法播放。";
    }
    updateAmbienceState();
  }
});
window.addEventListener("pagehide", () => ambienceTrack.pause());
ambienceToggle.hidden = false;
