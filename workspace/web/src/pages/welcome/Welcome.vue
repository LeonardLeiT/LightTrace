<script setup lang="ts">
import Icon from '../../components/Icon.vue'
</script>
<template>
  <main class="welcome">
    <section aria-labelledby="welcome-title">
      <img src="/assets/lighttrace.png" alt="" width="84" height="84">
      <h1 id="welcome-title">Welcome to LightTrace</h1>
      <p class="intro">Connect a model provider to start your research workspace.</p>
      <button class="start" @click="$router.push('/providers')">
        Set up provider <Icon name="forward" />
      </button>
      <p class="hint">You can change providers anytime in Settings.</p>
    </section>
  </main>
</template>

<style scoped>
.welcome {
  position: relative;
  isolation: isolate;
  min-height: 100vh;
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: 40px 24px;
  overflow: hidden;
  text-align: center;
  color: var(--ink);
  background:
    radial-gradient(ellipse at 50% 32%, #fff 0%, #ffffffd9 24%, transparent 58%),
    radial-gradient(ellipse at 7% 65%, #ddf8ff 0%, transparent 52%),
    radial-gradient(ellipse at 94% 60%, #e9e6ff 0%, transparent 54%),
    #f9fbff;
}

/* Fine contours fade out around the text and controls. */
.welcome::before,
.welcome::after {
  content: "";
  position: absolute;
  z-index: -1;
  inset: 0;
  pointer-events: none;
  mask-image: linear-gradient(90deg, #000, transparent 39%, transparent 61%, #000);
}

.welcome::before {
  background: repeating-radial-gradient(ellipse 90% 70% at -12% 115%,
    transparent 0 3.6%, #49bfe52b 3.65%, transparent 3.74%);
}

.welcome::after {
  background: repeating-radial-gradient(ellipse 90% 70% at 112% 115%,
    transparent 0 3.6%, #7774e52b 3.65%, transparent 3.74%);
}

section {
  width: min(100%, 560px);
  margin-bottom: clamp(0px, 5vh, 48px);
}

img {
  display: block;
  width: clamp(72px, 10vh, 84px);
  height: auto;
  margin: 0 auto 26px;
  border-radius: 22%;
  box-shadow: 0 12px 26px #121d491c, 0 3px 6px #121d490d;
}

h1 {
  margin: 0;
  font-size: clamp(28px, 4vw, 38px);
  font-weight: 700;
  letter-spacing: -.045em;
  line-height: 1.2;
  text-wrap: balance;
}

.intro {
  max-width: 470px;
  margin: 13px auto 0;
  color: #53617a;
  font-size: 16px;
  line-height: 1.6;
  text-wrap: balance;
}

.start {
  width: min(100%, 284px);
  min-height: 50px;
  margin-top: clamp(32px, 6vh, 52px);
  border: 1px solid #101b46;
  border-radius: 13px;
  background: var(--ink);
  color: #fff;
  font-size: 15px;
  font-weight: 600;
  box-shadow: 0 6px 16px #101b4620;
  transition: background .18s, box-shadow .18s;
}

.start .ui-icon {
  width: 19px;
  height: 19px;
  margin-left: 6px;
  color: #79e6ff;
  transition: transform .18s;
}

.start:hover {
  background: #162858;
  box-shadow: 0 8px 22px #101b4630;
}

.start:hover .ui-icon { transform: translateX(3px); }
.start:focus-visible { outline: 3px solid #3277d4; }
.start:active { background: #060c25; }

.hint {
  margin: 16px 0 0;
  font-size: 13px;
  color: #63708a;
  line-height: 1.55;
  text-wrap: balance;
}

@media (max-width: 600px) {
  .welcome::before, .welcome::after { opacity: .45; }
  .intro { font-size: 15px; }
}
@media (orientation: portrait) and (max-width: 800px) {
  .hint { display: none }
}

@media (max-height: 460px) {
  .welcome { padding-block: 18px; }
  section { margin-bottom: 0; }
  img { width: 56px; margin-bottom: 14px; }
  h1 { font-size: 28px; }
  .intro { margin-top: 8px; }
  .start { margin-top: 20px; }
  .hint { margin-top: 10px; }
}

@media (prefers-reduced-motion: reduce) {
  .start, .start .ui-icon { transition: none; }
  .start:hover .ui-icon { transform: none; }
}
</style>
