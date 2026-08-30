<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import ScanFrame from './ScanFrame.vue'

const props = defineProps({
  state: { type: String, default: 'no-face' },
  massAttendance: { type: Boolean, default: false },
  faces: { type: Array, default: () => [] },
})

const emit = defineEmits(['frame-captured', 'camera-error', 'camera-ready'])

const videoEl = ref(null)
const canvasEl = ref(null)
const stream = ref(null)
const cameraReady = ref(false)
const cameraError = ref('')

async function startCamera() {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    cameraError.value =
      'Camera access requires HTTPS when opening this app by an IP address. Open it through HTTPS and allow camera permission.'
    emit('camera-error', cameraError.value)
    return
  }

  try {
    stream.value = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    })
    if (videoEl.value) {
      videoEl.value.srcObject = stream.value
      await videoEl.value.play()
      cameraReady.value = true
      console.info(JSON.stringify({ event: 'camera_started' }))
      emit('camera-ready')
    }
  } catch (err) {
    cameraError.value =
      err.name === 'NotAllowedError'
        ? 'Camera access denied. Allow camera permission in this browser and reload.'
        : 'Could not access a camera on this device.'
    emit('camera-error', cameraError.value)
  }
}

function stopCamera() {
  stream.value?.getTracks().forEach((track) => track.stop())
  if (stream.value) console.info(JSON.stringify({ event: 'camera_stopped' }))
  stream.value = null
  cameraReady.value = false
}

function captureFrame({ quality = 0.88, cropToView = true, emitFrame = true } = {}) {
  if (!cameraReady.value || !videoEl.value || !canvasEl.value) return
  const video = videoEl.value
  const canvas = canvasEl.value
  const sourceWidth = video.videoWidth
  const sourceHeight = video.videoHeight
  if (!sourceWidth || !sourceHeight) return

  // Verification submits the complete source frame so all visible faces can
  // be detected. The optional crop remains for the unchanged enrollment UI.
  const viewAspectRatio = 3 / 4
  const sourceAspectRatio = sourceWidth / sourceHeight
  let sourceX = 0
  let sourceY = 0
  let cropWidth = sourceWidth
  let cropHeight = sourceHeight

  if (cropToView) {
    if (sourceAspectRatio > viewAspectRatio) {
      cropWidth = sourceHeight * viewAspectRatio
      sourceX = (sourceWidth - cropWidth) / 2
    } else {
      cropHeight = sourceWidth / viewAspectRatio
      sourceY = (sourceHeight - cropHeight) / 2
    }
  }

  canvas.width = Math.round(cropWidth)
  canvas.height = Math.round(cropHeight)
  const ctx = canvas.getContext('2d')
  ctx.drawImage(video, sourceX, sourceY, cropWidth, cropHeight, 0, 0, canvas.width, canvas.height)
  const dataUrl = canvas.toDataURL('image/jpeg', quality)
  if (emitFrame) emit('frame-captured', dataUrl)
  return dataUrl
}

defineExpose({ captureFrame })

onMounted(startCamera)
onBeforeUnmount(stopCamera)
</script>

<template>
  <ScanFrame :state="state" :mass-attendance="massAttendance">
    <video ref="videoEl" class="feed" playsinline muted></video>
    <div v-if="massAttendance" class="face-overlay" aria-live="polite">
      <div
        v-for="(face, index) in faces"
        :key="`${face.bbox?.join('-')}-${index}`"
        class="face-box"
        :class="face.recognized ? 'recognized' : 'unknown'"
        :style="{
          left: `${100 - ((face.bbox[2] / videoEl?.videoWidth) * 100)}%`,
          top: `${(face.bbox[1] / videoEl?.videoHeight) * 100}%`,
          width: `${((face.bbox[2] - face.bbox[0]) / videoEl?.videoWidth) * 100}%`,
          height: `${((face.bbox[3] - face.bbox[1]) / videoEl?.videoHeight) * 100}%`,
        }"
      >
        <span>{{ face.recognized ? face.name : 'Unknown' }}</span>
      </div>
    </div>
    <canvas ref="canvasEl" class="hidden-canvas"></canvas>
    <p v-if="cameraError" class="camera-error">{{ cameraError }}</p>
    <p v-else-if="!cameraReady" class="camera-loading">Requesting camera…</p>
  </ScanFrame>
</template>

<style scoped>
.feed {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  transform: scaleX(-1); /* mirror, like a normal webcam preview */
}

.face-overlay { position: absolute; inset: 0; z-index: 2; pointer-events: none; }
.face-box { position: absolute; box-sizing: border-box; border: 3px solid var(--danger); color: #fff; }
.face-box.recognized { border-color: var(--success); }
.face-box span { position: absolute; left: -3px; top: calc(100% + 4px); max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding: 3px 6px; border-radius: 3px; background: var(--danger); font: 600 .72rem var(--font-mono); }
.face-box.recognized span { background: var(--success); color: #052015; }

.hidden-canvas {
  display: none;
}

.camera-error,
.camera-loading {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 0 32px;
  font-size: 0.85rem;
  color: var(--text-muted);
  z-index: 3;
}

.camera-error {
  color: var(--danger);
}
</style>
