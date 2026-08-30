<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { deleteStudent, getStudents, getSystemStats, getModelResources } from '../api'

const students = ref([]); const totalStudents = ref(0); const currentPage = ref(1); const totalPages = ref(1); const stats = ref(null); const modelResources = ref([]); const query = ref(''); const error = ref(''); const busy = ref('')
const router = useRouter()
let timer

async function refresh() {
  try {
    const [studentsData, statsData, modelResData] = await Promise.all([
      getStudents(query.value, currentPage.value),
      getSystemStats(),
      getModelResources(),
    ])
    students.value = studentsData.items
    totalStudents.value = studentsData.total
    totalPages.value = studentsData.pages
    stats.value = statsData
    modelResources.value = modelResData
    error.value = ''
  }
  catch (err) { error.value = err.message }
}

function handleSearch() {
  currentPage.value = 1
  refresh()
}

function prevPage() {
  if (currentPage.value > 1) {
    currentPage.value--
    refresh()
  }
}

function nextPage() {
  if (currentPage.value < totalPages.value) {
    currentPage.value++
    refresh()
  }
}

function imageUrl(student) {
  if (!student.image_url) return ''
  const version = encodeURIComponent(student.last_updated || '')
  return `${import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'}${student.image_url}?v=${version}`
}
function chooseUpdate(student) { router.push({ name: 'register', query: { update: student.student_id } }) }
async function remove(student) { if (!confirm(`Delete ${student.name} (${student.student_id}) permanently?`)) return; busy.value=student.student_id
  try { await deleteStudent(student.student_id); await refresh() } catch (err) { error.value=err.message } finally { busy.value='' } }
onMounted(async()=>{ await refresh(); timer=window.setInterval(refresh, 4000) }); onBeforeUnmount(()=>clearInterval(timer))
</script>
<template>
  <div class="page"><div class="intro"><p class="eyebrow">Operations</p><h1>Student management</h1><p class="lede">Live enrollment inventory, recognition infrastructure, and safe face lifecycle controls.</p></div>
    <p v-if="error" class="feedback error">{{ error }}</p>
    <section v-if="stats" class="stats"><div><span>FAISS</span><strong>{{ stats.faiss.backend.toUpperCase() }}</strong></div><div><span>Vectors</span><strong>{{ stats.faiss.vector_count.toLocaleString() }}</strong></div><div><span>Index size</span><strong>{{ (stats.faiss.index_size_bytes / 1048576).toFixed(1) }} MB</strong></div><div><span>CPU / RAM</span><strong>{{ stats.cpu_percent }}% / {{ stats.ram_used_mb }} MB</strong></div><div><span>GPU</span><strong>{{ stats.gpu.available ? `${stats.gpu.name} · ${stats.gpu.utilization_percent}%` : 'Unavailable' }}</strong></div><div><span>Auth p95</span><strong>{{ stats.recognition_latency_ms.p95 ?? '—' }} ms</strong></div></section>

    <section class="model-resources"><div class="section-heading"><div><p class="eyebrow">Model telemetry</p><h2>Per-model consumption</h2></div><small>CPU is the live average for that model's calls. RAM/GPU are measured at load time; detection and recognition share one loaded model pack, so they show the same RAM/GPU figure.</small></div>
      <div class="table-wrap"><table><thead><tr><th>Model</th><th>Stage</th><th>CPU</th><th>RAM</th><th>GPU</th></tr></thead><tbody><tr v-for="row in modelResources" :key="row.model"><td><strong>{{ row.model }}</strong></td><td>{{ row.stage }}</td><td>{{ row.cpu_percent }}%</td><td>{{ row.ram_mb ?? '—' }} MB</td><td>{{ row.gpu_mb ?? '—' }} MB</td></tr><tr v-if="!modelResources.length"><td colspan="5">No model telemetry is available yet.</td></tr></tbody></table></div>
    </section>

    <div class="toolbar">
      <input v-model="query" placeholder="Search ID or name" @input="handleSearch">
      <div class="pagination" v-if="totalPages > 1">
        <button class="btn ghost" @click="prevPage" :disabled="currentPage === 1">Previous</button>
        <span class="page-info">Page {{ currentPage }} of {{ totalPages }}</span>
        <button class="btn ghost" @click="nextPage" :disabled="currentPage === totalPages">Next</button>
      </div>
      <span>{{ totalStudents }} students</span>
    </div>
    <div class="table-wrap"><table><thead><tr><th>Face</th><th>Student</th><th>Embeddings</th><th>Last updated</th><th>Actions</th></tr></thead><tbody><tr v-for="student in students" :key="student.student_id"><td><img v-if="student.image_url" :src="imageUrl(student)" class="avatar"><span v-else>—</span></td><td><strong>{{ student.name }}</strong><small>{{ student.student_id }}</small></td><td>{{ student.embedding_count }}</td><td>{{ student.last_updated ? new Date(student.last_updated).toLocaleString() : '—' }}</td><td><button type="button" class="btn ghost update" :disabled="busy === student.student_id" @click="chooseUpdate(student)">Update face</button><button type="button" class="btn danger" :disabled="busy === student.student_id" @click="remove(student)">Delete</button></td></tr><tr v-if="!students.length"><td colspan="5">No students found.</td></tr></tbody></table></div>
  </div>
</template>
<style scoped>
.page{width:100%;max-width:1480px;margin:auto}.intro{margin-bottom:25px}.eyebrow{font:0.72rem var(--font-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}h1,h2{font-family:var(--font-display);margin:8px 0}.lede,small,.toolbar{color:var(--text-muted)}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:24px}.stats div{background:var(--panel);border:1px solid var(--border-soft);padding:14px;border-radius:var(--radius-md)}.stats span{display:block;color:var(--text-muted);font-size:.72rem}.stats strong{display:block;margin-top:6px;font-family:var(--font-mono);font-size:.88rem}.model-resources{margin:0 0 24px}.section-heading{display:flex;justify-content:space-between;gap:20px;align-items:end;margin-bottom:10px}.section-heading small{max-width:430px}.toolbar{display:flex;justify-content:space-between;align-items:center;margin:12px 0}.toolbar input{padding:10px;background:var(--panel);border:1px solid var(--border-soft);border-radius:var(--radius-sm);color:var(--text-primary)}.pagination{display:flex;align-items:center;gap:12px}.page-info{font-size:0.85rem}.table-wrap{overflow:auto;border:1px solid var(--border-soft);border-radius:var(--radius-md)}table{width:100%;border-collapse:collapse}th,td{padding:12px;text-align:left;border-bottom:1px solid var(--border-soft);white-space:nowrap}th{font-size:.72rem;text-transform:uppercase;color:var(--text-muted)}td strong,td small{display:block}.avatar{height:40px;width:40px;border-radius:50%;object-fit:cover}.btn{margin-right:6px;padding:7px 10px}.update{border-color:var(--accent);color:var(--accent);cursor:pointer}.update:hover:not(:disabled){background:var(--accent-dim)}.danger{border-color:var(--danger);color:var(--danger)}@media(max-width:700px){.stats{grid-template-columns:repeat(2,1fr)}.section-heading{display:block}.toolbar{flex-direction:column;gap:10px;align-items:flex-start}}
</style>