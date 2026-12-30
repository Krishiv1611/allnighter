// Who speaks in the video: a computer voice from the menu, or we read the scenes aloud.

let recorder = null; // only while somebody speaks

async function fillVoices() {
  const voices = await (await fetch("/static/voices.json")).json();
  const groups = {};
  for (const [id, { name, language, place, sounds }] of Object.entries(voices)) {
    groups[language] ??= Object.assign(makeElement("optgroup"), { label: language });
    groups[language].append(makeOption(id, `${place ? `${name}, ${place}` : name}: ${sounds}`, false));
  }
  find("voice").append(...Object.values(groups));
  if (plan) showVoice();
}

function showVoice() {
  if (!isInUse(find("voice").parentElement)) find("voice").value = plan.voice;
  find("readings-empty").hidden = plan.scenes.length > 0;
  find("readings-hint").hidden = !plan.scenes.length;
  if (!recorder) redraw("readings", plan.scenes, () => plan.scenes.map(makeReading));
}

function openVoices() {
  openForm("voice-dialog");
}

function makeReading(scene) {
  const row = makeElement("li");
  const controls = makeElement("div", "inline");
  const file = makeElement("input");
  Object.assign(file, { type: "file", accept: "audio/*,video/*" });
  file.addEventListener("change", () => file.files[0] && saveReading(scene.id, file.files[0]));
  controls.append(makeButton(scene.recorded ? "Record again" : "Record", (button) => record(scene.id, button)), makeButton("Choose a sound file", () => file.click(), "quiet"));
  row.append(makeElement("p", "words", scene.say), controls);
  if (scene.recorded) {
    const sound = Object.assign(makeElement("audio"), { controls: true, preload: "none", src: `/api/file/voice-${scene.id}?${scene.recorded}` });
    sound.setAttribute("aria-label", "Your recording");
    controls.append(sound, makeButton("Delete", () => act("recording", { id: scene.id }), "quiet"));
  }
  return row;
}

async function record(id, button) {
  if (recorder) return recorder.stop();
  find("reading-result").textContent = "";
  let microphone;
  try {
    microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (error) {
    find("reading-result").textContent = "This window can't use your microphone. Allow it when the browser asks, or choose a sound file.";
    return;
  }
  const parts = [];
  recorder = new MediaRecorder(microphone);
  recorder.addEventListener("dataavailable", (event) => parts.push(event.data));
  recorder.addEventListener("stop", async () => {
    microphone.getTracks().forEach((track) => track.stop());
    const sound = new Blob(parts, { type: recorder.mimeType });
    recorder = null;
    delete drawn.readings; // the buttons must come back, also if saving fails
    await saveReading(id, sound);
  });
  recorder.start();
  for (const other of find("readings").querySelectorAll("button")) other.disabled = other !== button;
  button.textContent = "Stop";
  button.classList.add("recording");
}

function saveReading(id, sound) {
  return new Promise((done) => {
    const reader = new FileReader();
    reader.addEventListener("load", async () => {
      find("reading-result").textContent = "";
      try {
        await sendToAllnighter("plan/recording", { id, sound: reader.result });
      } catch (error) {
        find("reading-result").textContent = error.message;
      }
      document.activeElement.blur();
      done(refresh());
    });
    reader.readAsDataURL(sound);
  });
}

async function listen() {
  const [button, result, sample] = [find("listen"), find("voice-result"), find("sample")];
  button.disabled = true;
  result.textContent = "";
  try {
    await sendToAllnighter("plan/voice/listen", { voice: find("voice").value });
    sample.src = `/api/file/sample?${Date.now()}`;
    sample.hidden = false;
    await sample.play();
  } catch (error) {
    result.textContent = error.message;
  }
  button.disabled = false;
}

find("voice").addEventListener("change", () => act("voice", { voice: find("voice").value }));
find("listen").addEventListener("click", listen);
find("voice-dialog").addEventListener("close", () => {
  recorder?.stop(); // the microphone is off when nobody sees its button any more, and what was said is saved
  find("sample").pause();
});
fillVoices();
