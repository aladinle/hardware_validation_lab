(() => {
    const poll = document.getElementById("job-poll");
    const feedback = document.getElementById("poll-feedback");
    const cancel = document.getElementById("cancel-run");
    let status = document.getElementById("job-status");
    let stopped = false;

    function announce(message) {
        if (feedback.textContent !== message) feedback.textContent = message;
    }

    async function refresh() {
        if (stopped) return;
        if (!document.hidden) {
            const controller = new AbortController();
            const timeout = setTimeout(() => controller.abort(), 8000);
            try {
                const response = await fetch(poll.dataset.statusUrl, {
                    cache: "no-store", credentials: "same-origin", signal: controller.signal,
                });
                if (response.redirected || [401, 403, 404].includes(response.status)) {
                    status.replaceChildren();
                    cancel.hidden = true;
                    stopped = true;
                    announce("This status is no longer available. Refresh to sign in or check access.");
                    return;
                }
                if (!response.ok) throw new Error("Status unavailable");
                const next = new DOMParser().parseFromString(await response.text(), "text/html").getElementById("job-status");
                if (!next) throw new Error("Missing job status");
                const changed = next.textContent.trim() !== status.textContent.trim();
                if (changed && !status.contains(document.activeElement)) {
                    status.replaceWith(next);
                    status = next;
                }
                cancel.hidden = next.dataset.canCancel !== "yes";
                const lifecycle = next.querySelector("p").textContent.trim();
                const summary = [lifecycle, next.querySelector("#cancellation-progress")?.textContent.trim(),
                    next.querySelector("#job-outcome").textContent.trim()].filter(Boolean).join(". ");
                announce(`Live. ${summary}`);
            } catch {
                announce("Status refresh failed. Showing the last known state. Retrying automatically.");
            } finally {
                clearTimeout(timeout);
            }
        }
        setTimeout(refresh, 4000);
    }

    cancel.addEventListener("submit", () => { stopped = true; });
    announce("Loading current status…");
    refresh();
})();
