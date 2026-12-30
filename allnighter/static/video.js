// The page "Video": the finished file, or what is still missing. Who speaks in it stands in voice.js.

function describeVideoLimit() {
  const seconds = plan.brief?.video_seconds;
  if (seconds === 0) return "The rules ask for no video";
  if (!seconds) return "What judges see first";
  return seconds % 60 ? `At most ${seconds} seconds` : `At most ${seconds / 60} ${seconds === 60 ? "minute" : "minutes"}`;
}

function describeVideoPlace(video) {
  return video.person === plan.me ? "You made the video, but its file isn't in this folder. Make it again, or look on your other laptop." : `The video is on ${video.person}'s laptop. Ask them for the file.`;
}

function isMakingVideo() {
  return isJobRunning() && (["video", "preview"].includes(plan.job.name) || plan.job.step === "video");
}

// Why there is no player yet, and the one thing that leads on.
function describeNoVideo() {
  const { video, scenes, tasks, skipped } = plan, icon = "video";
  const open = tasks.filter((task) => task.status === "open" && task.kind !== "submit").length;
  if (isMakingVideo()) return { icon, title: "The video is being made", text: "This takes a few minutes. The bar at the bottom says what happens right now.", link: false };
  if (video) return { icon, title: "The file isn't on this laptop", text: describeVideoPlace(video), ...(scenes.length ? {} : { link: false }) };
  if (scenes.length) return { icon, title: "The story is ready", text: "Allnighter films your real app, adds the voice and the music, and builds the file. This takes a few minutes." };
  if (skipped.includes("video")) return { icon, title: "You left the video out", text: "Judges often look at it first. You can take the step back on the page Overview.", link: ["Open Overview", "tonight"] };
  return open ? { icon, title: "The video comes last", text: `An agent films your real app, so finish the tasks first. ${open === 1 ? "1 is" : `${open} are`} still open.`, link: ["Go to the tasks", "build"] }
    : { icon, title: "The video comes last", text: "An agent writes the story first. That happens as one of the next steps.", link: ["See the next step", "tonight"] };
}

function showVideo() {
  const { video, pictures, scenes } = plan, isHere = Boolean(pictures.video), isCarded = hasCard("video");
  const facts = [`${Math.round(video?.seconds)} seconds`, video?.voice && `voice: ${video.voice}`, video?.music && `music: ${video.music}`].filter(Boolean).join(", ");
  tellHead("video", "Video", isHere && video ? facts : describeVideoLimit());
  const needsBlank = !isHere && !(isCarded && !scenes.length && !video); // the card says the same
  placeButton("video", "start-video", needsBlank && describeNoVideo());
  if (isHere || !scenes.length) find("start-video").hidden = true; // to make it again is rare, so that stands in the menu
  find("start-video").disabled = isJobRunning();
  find("video").hidden = !isHere;
  const address = isHere ? `/api/file/video?${pictures.video}` : "";
  if (address && find("video").getAttribute("src") !== address) find("video").src = address;
  find("scenes-block").hidden = !pictures.overview;
  const overview = `/api/file/overview?${pictures.overview}`;
  if (pictures.overview && find("overview").getAttribute("src") !== overview) find("overview").src = overview;
  showEyes("video");
  showVoice();
}

PAGE_MENUS.video = () => {
  const canMake = plan.scenes.length > 0 && !isJobRunning();
  return [
    { name: "Choose a voice", detail: "A computer voice, or your own", icon: "play", work: openVoices },
    canMake && { name: "Make preview pictures", detail: "One picture of each scene, in a minute", icon: "video", work: () => startWork("preview") },
    canMake && plan.pictures.video && { name: "Make the video again", detail: "With the newest version of your project", icon: "refresh", work: () => startWork("video") },
  ].filter(Boolean);
};

connectStart("start-video", "video-result", () => ({ what: "video" }));
