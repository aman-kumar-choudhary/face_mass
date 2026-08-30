<script setup>
// Registration keeps its existing guided single-face viewfinder. Only the
// attendance screen opts into the rectangular, full-frame presentation.
defineProps({
  state: { type: String, default: 'no-face' }, // no-face | misaligned | ready | scanning | success | danger
  massAttendance: { type: Boolean, default: false },
})
</script>

<template>
  <div class="scan-frame" :class="[state, { 'mass-attendance': massAttendance }]">
    <template v-if="!massAttendance">
      <span class="corner tl"></span><span class="corner tr"></span>
      <span class="corner bl"></span><span class="corner br"></span>
      <div class="oval-guide"></div>
    </template>
    <div v-if="state === 'ready' || state === 'scanning'" class="sweep"></div>
    <slot />
  </div>
</template>

<style scoped>
.scan-frame { position: relative; width: min(100%, 320px); aspect-ratio: 3 / 4; margin: 0 auto; border-radius: 50%; overflow: hidden; background: #05070a; border: 2px solid rgba(204, 216, 226, .22); transition: border-color .25s ease, box-shadow .25s ease; }
.corner { display: none; }
.oval-guide { position: absolute; top: 50%; left: 50%; width: 76%; height: 86%; transform: translate(-50%, -50%); border: 2px dashed rgba(199, 212, 223, .28); border-radius: 50%; z-index: 1; pointer-events: none; }
.sweep { position: absolute; left: 0; right: 0; height: 2px; background: linear-gradient(90deg, transparent, var(--accent), transparent); box-shadow: 0 0 14px var(--accent); animation: sweep-move 1.6s ease-in-out infinite; z-index: 2; pointer-events: none; }
@keyframes sweep-move { 0% { top: 8%; } 50% { top: 92%; } 100% { top: 8%; } }
.ready .corner, .scanning .corner, .ready .oval-guide, .scanning .oval-guide { border-color: var(--success); }
.ready, .scanning { border-color: var(--success-dim); box-shadow: 0 0 22px rgba(61, 220, 132, .18); }
.success .corner { border-color: var(--success); }.success { border-color: var(--success-dim); box-shadow: 0 0 22px rgba(61, 220, 132, .18); }
.danger .corner, .misaligned .corner, .danger .oval-guide, .misaligned .oval-guide { border-color: var(--danger); }
.danger, .misaligned { border-color: var(--danger-dim); box-shadow: 0 0 22px rgba(240, 97, 107, .16); }
.no-face .corner, .no-face .oval-guide { border-color: rgba(44, 73, 97, .9); }

.scan-frame.mass-attendance { width: min(100%, 960px); aspect-ratio: 4 / 3; border-radius: var(--radius-lg); }
.mass-attendance.scanning { border-color: var(--accent-dim); box-shadow: 0 0 22px rgba(69, 214, 196, .15); }
.mass-attendance .sweep { z-index: 3; }
</style>
