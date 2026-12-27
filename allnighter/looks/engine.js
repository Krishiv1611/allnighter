// Added by Python to every look. The look only draws; this file moves the time, picture by picture.
window.prepare = async (scene, seconds, captions, product) => {
  if (typeof window.draw !== "function") throw new Error("The look must define draw(scene, seconds).");
  const style = document.createElement("style"); // transitions would run in real time and look different in every video
  style.textContent = "* { transition: none !important; caret-color: transparent; }";
  document.head.append(style);

  await window.draw(scene, seconds);
  const box = document.querySelector("[data-caption]");
  const screen = document.querySelector("img[data-product]");
  if (product.length && !screen) throw new Error(`The look shows no <img data-product> for "${scene.show}".`);

  const last = (list, time) => list.findLast((item) => item.start <= time + 0.001);
  async function showProduct(time) {
    const picture = last(product, time) || product[0];
    if (!picture || screen.dataset.shown === picture.file) return;
    screen.dataset.shown = picture.file;
    screen.src = picture.file;
    await screen.decode();
  }
  // Each word is a <span>. Words that were said get the class "said", and the current one gets "now".
  function showCaption(time) {
    if (!box) return;
    const caption = last(captions, time);
    box.replaceChildren(...(caption && time < caption.end ? caption.words : []).map(([start, word], index, words) => {
      const span = document.createElement("span");
      span.textContent = word + " ";
      if (start <= time + 0.001) span.className = index === words.length - 1 || words[index + 1][0] > time + 0.001 ? "said now" : "said";
      return span;
    }));
  }

  await showProduct(0);
  await Promise.all([...document.images].filter((image) => image.src).map((image) => image.decode()));
  await document.fonts.ready;
  const animations = document.getAnimations();
  animations.forEach((animation) => animation.pause());
  window.seek = async (time) => {
    animations.forEach((animation) => { animation.currentTime = time * 1000; });
    showCaption(time);
    if (product.length) await showProduct(time);
    if (window.frame) await window.frame(time);
  };
  // Only these moments need new pictures. Between them, nothing moves.
  return {
    always: Boolean(window.frame),
    moving: animations.map((animation) => {
      const { delay, endTime } = animation.effect.getComputedTiming();
      return [delay / 1000, Math.min(endTime / 1000, seconds)];
    }),
    moments: [...product.map((picture) => picture.start), ...captions.flatMap((caption) => [caption.end, ...caption.words.map(([start]) => start)])],
  };
};

// Finds what a person would see at once: text that is cut off, or that lies on the product or on other text.
window.review = () => {
  const texts = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const element = walker.currentNode.parentElement;
    if (!walker.currentNode.textContent.trim() || !element.checkVisibility({ opacityProperty: true }) || ["SCRIPT", "STYLE"].includes(element.tagName)) continue;
    const range = document.createRange();
    range.selectNodeContents(walker.currentNode);
    const owner = element.closest("[data-caption]") || element;
    const { left, right, top, bottom } = range.getBoundingClientRect();
    const empty = parseFloat(getComputedStyle(element).fontSize) / 4; // fonts keep free space above and below the letters
    texts.push({ owner, words: walker.currentNode.textContent.trim().slice(0, 40), box: { left, right, top: top + empty, bottom: bottom - empty } });
  }
  const overlap = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 8 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 8;
  const screen = document.querySelector("img[data-product]")?.getBoundingClientRect();
  const found = [];
  texts.forEach(({ owner, words, box }, index) => {
    if (box.left < -2 || box.top < -2 || box.right > innerWidth + 2 || box.bottom > innerHeight + 2) found.push(`"${words}" is cut off by the edge`);
    if (screen && overlap(box, screen)) found.push(`"${words}" lies on the product`);
    const other = texts.slice(index + 1).find((next) => next.owner !== owner && overlap(box, next.box));
    if (other) found.push(`"${words}" lies on "${other.words}"`);
  });
  return [...new Set(found)];
};
