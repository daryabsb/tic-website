// Client area (T53, D97): "Share" opens the phone's own share sheet, "Copy link" puts
// the page's link on the clipboard. Both buttons stay hidden where the browser cannot do
// it; the QR code, the link text and the WhatsApp and email links work without this script.

const done = document.querySelector("[data-share-done]");

for (const button of document.querySelectorAll("[data-share]")) {
  const kind = button.dataset.share;
  if (kind === "native" && navigator.share) button.hidden = false;
  if (kind === "copy" && navigator.clipboard) button.hidden = false;
  button.addEventListener("click", async () => {
    const url = button.dataset.url;
    try {
      if (kind === "native") {
        await navigator.share({ title: button.dataset.title, url });
      } else {
        await navigator.clipboard.writeText(url);
        if (done) {
          // Clear, then set on the next frame, so a second copy is announced again.
          done.textContent = "";
          requestAnimationFrame(() => { done.textContent = done.dataset.shareDone; });
        }
      }
    } catch {
      // The visitor closed the share sheet, or the clipboard was refused: nothing to do.
    }
  });
}
