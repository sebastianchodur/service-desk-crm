// Opens the public demo every 10 minutes so Render's free plan does not put it to sleep
// (it sleeps after 15 minutes without visitors, and the first visit then waits about a minute).
// GitHub's scheduled workflow did the same, but GitHub started it only every few hours.
const DEMO = "https://vektra-crm-demo.onrender.com/api/meta";

export default {
  async scheduled(_event, _env, ctx) {
    ctx.waitUntil(
      fetch(DEMO, { headers: { "user-agent": "vektra-crm-keep-awake" } }).then((r) =>
        console.log(`HTTP ${r.status}`),
      ),
    );
  },
};
