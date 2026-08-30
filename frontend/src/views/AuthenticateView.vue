<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import CameraCapture from '../components/CameraCapture.vue'
import { authenticateFace, getModelStatus, setActiveModels } from '../api'

const cameraRef = ref(null)
const scanState = ref('no-face')
const faces = ref([])
const guidance = ref('Waiting for the camera…')
const errorMessage = ref('')
const modelStatus = ref({ active: { detection: 'SCRFD', liveness: 'MiniFASNet', recognition: 'ArcFace' }, available: {} })
const modelError = ref('')
const switchingModels = ref(false)
const evaluationRows = ref([])

let timer = null
let requestActive = false
let isActive = true
const FRAME_INTERVAL_MS = 700

function scheduleFrame(delay = FRAME_INTERVAL_MS) {
  if (!isActive) return
  window.clearTimeout(timer)
  timer = window.setTimeout(processFrame, delay)
}

async function processFrame() {
  if (!isActive || requestActive || !cameraRef.value) return
  const frame = cameraRef.value.captureFrame({ quality: 0.78, cropToView: false, emitFrame: false })
  if (!frame) return scheduleFrame(150)
  requestActive = true
  scanState.value = 'scanning'
  try {
    const response = await authenticateFace({ imageBase64: frame })
    faces.value = response.faces || []
    const recognized = faces.value.filter((face) => face.recognized)
    scanState.value = recognized.length ? 'success' : (faces.value.length ? 'danger' : 'no-face')
    guidance.value = response.message
    errorMessage.value = ''
    const timestamp = new Date().toLocaleTimeString()
    evaluationRows.value = faces.value.map((face, index) => ({
      id: `${Date.now()}-${index}`, timestamp, person: face.name || 'Unknown',
      similarity: face.similarity_score, liveness: face.liveness_score,
      decision: face.recognized ? 'Present' : 'Unknown', attendance: face.attendance_recorded ? 'Marked now' : (face.recognized ? 'Already present' : '—'),
    })).concat(evaluationRows.value).slice(0, 100)
  } catch (err) {
    errorMessage.value = err.message || 'Attendance request failed.'
    guidance.value = 'Unable to process this frame. Retrying…'
    scanState.value = 'danger'
  } finally {
    requestActive = false
    scheduleFrame()
  }
}

async function changeModel(stage, event) {
  const previous = modelStatus.value.active[stage]
  const selected = event.target.value
  if (selected === previous) return
  switchingModels.value = true
  modelError.value = ''
  try { modelStatus.value = await setActiveModels({ [stage]: selected }) }
  catch (err) { modelError.value = err.message || 'Model change failed.'; event.target.value = previous }
  finally { switchingModels.value = false }
}

function optionsFor(stage) { return modelStatus.value.available?.[stage] || [] }
function percent(value) { return value == null ? '—' : `${(value * 100).toFixed(1)}%` }
function handleCameraError(message) { errorMessage.value = message; isActive = false; window.clearTimeout(timer) }

onMounted(async () => {
  try { modelStatus.value = await getModelStatus() }
  catch (err) { modelError.value = err.message || 'Could not load models.' }
})
onBeforeUnmount(() => { isActive = false; window.clearTimeout(timer) })
</script>

<template>
  <div class="page">
    <div class="intro">
      <p class="eyebrow">Step 02 — Mass attendance</p>
      <h1>Mark attendance from the live camera</h1>
      <p class="lede">The complete camera frame is scanned continuously. Every recognized student is marked present once for the day.</p>
    </div>

    <section class="model-panel" aria-label="Live model selection">
      <div><p class="panel-label">Active pipeline</p><p class="panel-note">Changes apply to the next frame.</p></div>
      <label v-for="stage in ['detection', 'liveness', 'recognition']" :key="stage" class="model-field">
        <span>{{ stage }} model</span>
        <select :value="modelStatus.active[stage]" :disabled="switchingModels" @change="changeModel(stage, $event)">
          <option v-for="option in optionsFor(stage)" :key="option.name" :value="option.name" :disabled="!option.available">{{ option.name }}{{ option.available ? '' : ' (not configured)' }}</option>
        </select>
      </label>
      <p v-if="modelError" class="model-error">{{ modelError }}</p>
    </section>

    <section class="camera-section">
      <CameraCapture ref="cameraRef" :state="scanState" :faces="faces" mass-attendance @camera-ready="scheduleFrame(0)" @camera-error="handleCameraError" />
      <p class="guidance" :class="scanState">{{ guidance }}</p>
      <p v-if="errorMessage" class="error-message">{{ errorMessage }}</p>
    </section>

    <section class="detections-panel">
      <div class="panel-heading"><div><p class="panel-label">Current frame</p><p class="panel-note">Green boxes are recognized students; red boxes are unknown or rejected faces.</p></div><span>{{ faces.length }} face{{ faces.length === 1 ? '' : 's' }}</span></div>
      <div v-if="faces.length" class="face-list">
        <article v-for="(face, index) in faces" :key="`${face.bbox.join('-')}-${index}`" class="face-result" :class="face.recognized ? 'recognized' : 'unknown'">
          <strong>{{ face.recognized ? face.name : 'Unknown' }}</strong>
          <span>{{ face.recognized ? `Similarity ${percent(face.similarity_score)}` : face.reason?.replaceAll('_', ' ') }}</span>
          <small v-if="face.attendance_recorded">Attendance marked</small>
          <small v-else-if="face.recognized">Already present today</small>
        </article>
      </div>
      <p v-else class="empty">No faces detected in the current frame.</p>
    </section>

    <section class="evaluation-panel">
      <div class="panel-heading"><div><p class="panel-label">Recognition log</p><p class="panel-note">Latest 100 detected-face outcomes.</p></div><span>{{ evaluationRows.length }} records</span></div>
      <div class="table-wrap"><table><thead><tr><th>Time</th><th>Person</th><th>Similarity</th><th>Live score</th><th>Decision</th><th>Attendance</th></tr></thead><tbody>
        <tr v-if="!evaluationRows.length"><td colspan="6" class="empty">Recognition results will appear here.</td></tr>
        <tr v-for="row in evaluationRows" :key="row.id"><td>{{ row.timestamp }}</td><td>{{ row.person }}</td><td>{{ percent(row.similarity) }}</td><td>{{ percent(row.liveness) }}</td><td :class="row.decision === 'Present' ? 'accepted' : 'rejected'">{{ row.decision }}</td><td>{{ row.attendance }}</td></tr>
      </tbody></table></div>
    </section>
  </div>
</template>

<style scoped>
.page { width: 100%; max-width: 1500px; margin: 0 auto; display: flex; flex-direction: column; gap: 28px; }
.eyebrow { margin: 0 0 10px; color: var(--accent); font: .72rem var(--font-mono); letter-spacing: .08em; text-transform: uppercase; }
h1 { margin: 0 0 10px; font-family: var(--font-display); font-size: 2rem; }.lede { margin: 0; max-width: 66ch; color: var(--text-muted); line-height: 1.55; }
.model-panel, .detections-panel, .evaluation-panel { border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--panel); padding: 18px; }
.model-panel { display: grid; grid-template-columns: 1.25fr repeat(3, 1fr); gap: 14px; align-items: end; }.panel-label { margin: 0; font-family: var(--font-display); font-weight: 600; }.panel-note { margin: 4px 0 0; color: var(--text-muted); font-size: .78rem; }.model-field { display: flex; flex-direction: column; gap: 6px; color: var(--text-muted); font-size: .74rem; text-transform: capitalize; } select { border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--panel-raised); color: var(--text-primary); padding: 9px; }.model-error { grid-column: 1 / -1; margin: 0; color: var(--danger); }
.camera-section { display: flex; flex-direction: column; gap: 10px; }.guidance, .error-message { margin: 0; text-align: center; color: var(--text-muted); }.guidance.success { color: var(--success); }.guidance.danger, .error-message { color: var(--danger); }
.panel-heading { display: flex; justify-content: space-between; gap: 14px; align-items: center; }.panel-heading > span { color: var(--text-faint); font: .75rem var(--font-mono); }.face-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-top: 16px; }.face-result { display: flex; flex-direction: column; gap: 5px; padding: 13px; border: 1px solid var(--danger-dim); border-radius: var(--radius-sm); }.face-result.recognized { border-color: var(--success-dim); background: rgba(61, 220, 132, .05); }.face-result span, .face-result small, .empty { color: var(--text-muted); font-size: .82rem; }.face-result small { color: var(--success); }
.table-wrap { margin-top: 14px; overflow: auto; border: 1px solid var(--border-soft); border-radius: var(--radius-sm); } table { width: 100%; min-width: 700px; border-collapse: collapse; font: .76rem var(--font-mono); } th, td { padding: 10px; border-bottom: 1px solid var(--border-soft); text-align: left; } th { background: var(--panel-raised); color: var(--text-muted); }.accepted { color: var(--success); }.rejected { color: var(--danger); }.empty { padding: 22px; text-align: center; }
@media (max-width: 760px) { .model-panel { grid-template-columns: 1fr; } h1 { font-size: 1.6rem; } }
</style>
