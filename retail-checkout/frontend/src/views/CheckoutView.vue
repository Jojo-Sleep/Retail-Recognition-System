<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import api, { getErrorMessage } from '../api'
import { useBillStore } from '../stores/bill'

const bill = useBillStore()
// 默认停在「上传图片」，只有点击「摄像头」页签时才请求并打开摄像头
const mode = ref<'camera' | 'upload'>('upload')

const PAYMENTS = [
  { value: 'wechat', label: '微信支付' },
  { value: 'alipay', label: '支付宝' },
  { value: 'cash', label: '现金' },
]
const payment = ref('wechat')

const video = ref<HTMLVideoElement>()
const canvas = ref<HTMLCanvasElement>()
const cameraReady = ref(false)
const cameraError = ref('')
const busy = ref(false)
const results = ref<any[]>([])
const message = ref('')
let stream: MediaStream | null = null

const fileInput = ref<HTMLInputElement>()
const preview = ref('')
const boxes = ref<any[]>([])
// 当前这张图片识别并入账的商品数量（product_id -> 件数），重新上传时用于从账单撤回
const currentBatch = ref<Record<number, number>>({})
const dragOver = ref(false)
const info = ref('')
const err = ref('')
const posted = computed(() => boxes.value.filter(b => b.product_id))

// 固定画布内的图片展示层：按原始宽高比缩放到固定画布中央，检测框画在图片层内
const frameEl = ref<HTMLDivElement>()
const frameSize = ref({ w: 0, h: 0 })
const imgSize = ref({ w: 960, h: 500 })
function measureFrame() {
  if (!frameEl.value) return
  frameSize.value = { w: frameEl.value.clientWidth, h: frameEl.value.clientHeight }
}
const stageStyle = computed(() => {
  const { w, h } = imgSize.value
  const { w: fw, h: fh } = frameSize.value
  if (!w || !h || !fw || !fh) return {}
  const scale = Math.min(fw / w, fh / h)
  return { width: Math.round(w * scale) + 'px', height: Math.round(h * scale) + 'px' }
})
function onImgLoad(e: Event) {
  const el = e.target as HTMLImageElement
  imgSize.value = { w: el.naturalWidth || 960, h: el.naturalHeight || 500 }
  measureFrame()
}

let cameraRequestId = 0

function stopCamera() {
  cameraRequestId++   // 让尚未完成的 getUserMedia 结果失效
  if (stream) {
    stream.getTracks().forEach(t => t.stop())
    stream = null
  }
  if (video.value) video.value.srcObject = null
  cameraReady.value = false
}

async function openCamera() {
  const reqId = ++cameraRequestId
  cameraError.value = ''
  try {
    const s = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment' }, audio: false,
    })
    // 请求期间用户已切回上传页或离开页面，立即释放摄像头
    if (reqId !== cameraRequestId || mode.value !== 'camera') {
      s.getTracks().forEach(t => t.stop())
      return
    }
    stream = s
    if (video.value) {
      video.value.srcObject = s
      await video.value.play()
    }
    cameraReady.value = true
  } catch (e: any) {
    if (reqId !== cameraRequestId) return
    cameraReady.value = false
    cameraError.value = e?.message || '无法打开摄像头'
  }
}

function switchMode(next: 'camera' | 'upload') {
  if (next === 'camera') {
    mode.value = 'camera'
    if (!stream) openCamera()
  } else {
    mode.value = 'upload'
    stopCamera()
  }
}

onMounted(() => {
  bill.load()
  window.addEventListener('resize', measureFrame)
})

onUnmounted(() => {
  stopCamera()
  window.removeEventListener('resize', measureFrame)
  if (preview.value) URL.revokeObjectURL(preview.value)
})

/* ---------- 摄像头识别 ---------- */
async function captureAndRecognize() {
  if (!video.value || !canvas.value || busy.value) return
  busy.value = true
  message.value = ''
  info.value = ''
  results.value = []
  try {
    const v = video.value
    const c = canvas.value
    c.width = v.videoWidth || 640
    c.height = v.videoHeight || 480
    c.getContext('2d')!.drawImage(v, 0, 0, c.width, c.height)
    const blob: Blob = await new Promise(resolve =>
      c.toBlob(b => resolve(b!), 'image/jpeg', 0.9)
    )
    const fd = new FormData()
    fd.append('file', blob, 'camera.jpg')
    const { data } = await api.post('/recognize/camera', fd, { timeout: 60000 })
    const list: any[] = data.data || []
    results.value = list
    let added = 0
    for (const it of list) {
      if (it.product_id) {
        await bill.addProduct(it.product_id, 1)
        added++
      }
    }
    if (added === 0) {
      message.value = '识别到商品，但商品库没有同名商品，未自动入账'
    }
  } catch (e: any) {
    message.value = '识别失败：' + getErrorMessage(e)
  } finally {
    busy.value = false
  }
}

/* ---------- 上传图片识别 ---------- */
function pickFile() {
  fileInput.value?.click()
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  input.value = ''   // 允许重复选择同一张图片
  if (f) upload(f)
}

function onDrop(e: DragEvent) {
  dragOver.value = false
  const f = e.dataTransfer?.files?.[0]
  if (f) upload(f)
}

async function withdrawCurrentBatch() {
  const batch = currentBatch.value
  currentBatch.value = {}
  if (!Object.keys(batch).length) return
  const byProduct = new Map<number, any>()
  for (const item of bill.items) byProduct.set(item.product_id, item)
  for (const [pidStr, qty] of Object.entries(batch)) {
    const item = byProduct.get(Number(pidStr))
    if (!item) continue
    const nextQty = item.quantity - qty
    if (nextQty <= 0) await bill.removeItem(item.id)
    else await bill.setQty(item.id, nextQty)
  }
}

async function upload(file: File) {
  if (busy.value) return
  busy.value = true
  info.value = ''
  err.value = ''
  try {
    // 重新上传图片：先撤回上一张图片识别并入账的商品
    await withdrawCurrentBatch()
  } catch (e: any) {
    err.value = '撤回上一张图片商品失败：' + getErrorMessage(e)
    busy.value = false
    return
  }
  boxes.value = []
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = URL.createObjectURL(file)
  try {
    const fd = new FormData()
    fd.append('file', file)
    const { data } = await api.post('/recognize/upload', fd, { timeout: 60000 })
    const list: any[] = data.data || []
    boxes.value = list
    let added = 0
    const batch: Record<number, number> = {}
    currentBatch.value = batch
    for (const it of list) {
      if (it.product_id) {
        await bill.addProduct(it.product_id, 1)
        batch[it.product_id] = (batch[it.product_id] || 0) + 1
        added++
      }
    }
    if (added) info.value = `识别完成，${added} 件商品已自动加入账单`
    else err.value = '识别完成，但商品库没有匹配到同名商品，未自动入账'
  } catch (e: any) {
    err.value = '识别失败：' + getErrorMessage(e)
  } finally {
    busy.value = false
  }
}

function boxStyle(b: any) {
  // 真实模型返回原图像素坐标，按图片实际尺寸换算成百分比
  const [x1, y1, x2, y2] = b.box || [0, 0, 0, 0]
  const { w, h } = imgSize.value
  return {
    left: (x1 / w * 100) + '%',
    top: (y1 / h * 100) + '%',
    width: ((x2 - x1) / w * 100) + '%',
    height: ((y2 - y1) / h * 100) + '%',
  }
}

async function changeQty(item: any, delta: number) {
  if (busy.value) return
  message.value = ''
  try {
    if (item.quantity + delta < 1) await bill.removeItem(item.id)
    else await bill.setQty(item.id, item.quantity + delta)
  } catch (e: any) {
    message.value = '修改数量失败：' + (e?.response?.data?.message || e?.message || '请重试')
    await bill.load()
  }
}

function clearRecognition() {
  results.value = []
  boxes.value = []
  currentBatch.value = {}
  info.value = ''
  err.value = ''
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
}

function takeAway() {
  if (!bill.items.length || busy.value) return
  // 未结算前拿走当前托盘里的商品：只清空当前识别画面/结果，账单明细保留，后续识别继续往上累积
  message.value = ''
  clearRecognition()
  info.value = '已拿走当前托盘商品，账单保留，可继续拍照或上传图片识别新的商品'
}

async function cancelCurrentBill() {
  if (!bill.billId || busy.value) return
  busy.value = true
  message.value = ''
  info.value = ''
  err.value = ''
  try {
    // 取消账单：作废当前未结算账单，下次识别重新开单
    await bill.cancelBill()
    clearRecognition()
    info.value = '账单已取消，可继续识别新的商品'
  } catch (e: any) {
    message.value = '取消账单失败：' + getErrorMessage(e)
  } finally {
    busy.value = false
  }
}

async function doCheckout() {
  if (!bill.items.length || busy.value) return
  busy.value = true
  try {
    await bill.checkout(payment.value)
    results.value = []
    boxes.value = []
    currentBatch.value = {}
    if (preview.value) URL.revokeObjectURL(preview.value)
    preview.value = ''
    message.value = ''
    info.value = '结算成功，账单已归档'
  } catch (e: any) {
    message.value = '结算失败：' + getErrorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="checkout">
    <!-- 左：商品识别 -->
    <div class="panel">
      <div class="panel-head">
        <h3>商品识别</h3>
        <span class="pill" :class="{ off: !cameraReady }">
          ● {{ cameraReady ? '摄像头已就绪' : '摄像头未就绪' }}
        </span>
      </div>

      <div class="tabs">
        <button class="tab" :class="{ active: mode === 'camera' }" @click="switchMode('camera')">摄像头</button>
        <button class="tab" :class="{ active: mode === 'upload' }" @click="switchMode('upload')">上传图片</button>
      </div>

      <!-- 摄像头画布：v-show 保留挂载，切回不重新打开摄像头 -->
      <div v-show="mode === 'camera'" class="cam">
        <video ref="video" class="cam-video" :class="{ hide: !cameraReady }" autoplay muted playsinline></video>
        <div v-if="!cameraReady" class="cam-hint">
          <div v-if="cameraError">无法打开摄像头：{{ cameraError }}</div>
          <div v-else>正在打开摄像头…</div>
          <div class="small">也可以点上方「上传图片」</div>
        </div>
        <div class="corner c1"></div><div class="corner c2"></div>
        <div class="corner c3"></div><div class="corner c4"></div>
        <div class="live">实时画面</div>
      </div>

      <!-- 上传图片画布 -->
      <template v-if="mode === 'upload'">
        <div v-if="!preview" class="dropzone" :class="{ over: dragOver }"
             @click="pickFile"
             @dragover.prevent="dragOver = true"
             @dragleave.prevent="dragOver = false"
             @drop.prevent="onDrop">
          <div class="dz-icon">⬆</div>
          <div>点击选择图片，或把图片拖到这里</div>
          <div class="small">支持 JPG / PNG，识别后自动入账</div>
        </div>

        <div v-else ref="frameEl" class="img-frame">
          <div class="img-stage" :style="stageStyle">
            <img :src="preview" class="img" alt="preview" @load="onImgLoad" />
            <div v-for="(b, i) in boxes" :key="i" class="dbox" :style="boxStyle(b)">
              <span>{{ b.name }} {{ (b.confidence * 100).toFixed(0) }}%</span>
            </div>
          </div>
        </div>
      </template>

      <input ref="fileInput" type="file" accept="image/*" style="display:none" @change="onFileChange" />

      <!-- 操作区 -->
      <div v-if="mode === 'camera'" class="actions">
        <button class="btn ghost" @click="switchMode('upload')">上传图片识别</button>
        <button class="btn" :disabled="!cameraReady || busy" @click="captureAndRecognize">
          {{ busy ? '识别中…' : '拍照识别并加入账单' }}
        </button>
      </div>
      <div v-else class="actions">
        <button class="btn ghost" @click="pickFile">{{ preview ? '重新上传图片' : '选择图片' }}</button>
      </div>

      <div v-if="info" class="banner green">✓ {{ info }}</div>
      <div v-if="err" class="banner red">{{ err }}</div>
      <div v-if="message" class="msg">{{ message }}</div>

      <!-- 摄像头识别结果卡片 -->
      <div v-if="mode === 'camera' && results.length" class="result-list">
        <div v-for="(r, i) in results" :key="i" class="result">
          <div class="thumb">图</div>
          <div class="result-info">
            <div class="name">{{ r.name }}</div>
            <div class="sub mono">
              条码 {{ r.barcode || '—' }} · 匹配度 {{ (r.confidence * 100).toFixed(1) }}%
              · ¥{{ r.sale_price ?? '—' }}
            </div>
          </div>
          <span class="chip" :class="{ miss: !r.product_id }">
            {{ r.product_id ? '✓ 已自动加入账单' : '未匹配商品库' }}
          </span>
        </div>
      </div>

      <!-- 上传识别自动入账列表 -->
      <div v-if="mode === 'upload' && boxes.length" class="auto-list">
        <div class="auto-head">
          <span>已自动入账（{{ posted.length }}）</span>
          <span class="sub">识别后自动入账单</span>
        </div>
        <div v-for="(b, i) in boxes" :key="i" class="auto-row">
          <span class="check">☑</span>
          <span class="grow">{{ b.name }}</span>
          <span class="mono sub">{{ (b.confidence * 100).toFixed(0) }}% · ¥{{ b.sale_price ?? '—' }}</span>
        </div>
      </div>

      <div class="foot-hint">识别结果自动匹配商品价格并加入账单，可继续识别下一件</div>
    </div>

    <!-- 右：当前账单 -->
    <div class="panel">
      <div class="panel-head">
        <h3>当前账单</h3>
        <div class="head-right">
          <span class="sub mono">{{ bill.billNo ? '#' + bill.billNo : '尚未开单' }}</span>
          <button class="cancel-bill" :disabled="!bill.billId || busy" @click="cancelCurrentBill">取消账单</button>
        </div>
      </div>

      <div v-if="!bill.items.length" class="empty">暂无商品，请先识别</div>
      <div v-else class="item-list">
        <div v-for="item in bill.items" :key="item.id" class="row">
          <div class="thumb">图</div>
          <div class="info">
            <div class="name">{{ item.product_name }}</div>
            <div class="sub mono">¥{{ item.unit_price.toFixed(2) }} / 件</div>
          </div>
          <div class="qty">
            <button @click="changeQty(item, -1)">−</button>
            <span class="mono">{{ item.quantity }}</span>
            <button @click="changeQty(item, 1)">+</button>
          </div>
          <div class="subtotal">
            <span class="label">小计</span>
            <span class="mono">¥{{ item.subtotal.toFixed(2) }}</span>
          </div>
        </div>
      </div>

      <div class="summary">
        <div class="line"><span>商品件数</span><span class="mono">{{ bill.count }} 件</span></div>
        <div class="line"><span>商品小计</span><span class="mono">¥{{ bill.total.toFixed(2) }}</span></div>
      </div>
      <div class="total"><span>合计</span><span class="mono big">¥ {{ bill.total.toFixed(2) }}</span></div>

      <div class="pay-label">支付方式</div>
      <div class="payrow">
        <button v-for="p in PAYMENTS" :key="p.value"
                :class="{ active: payment === p.value }" @click="payment = p.value">
          {{ p.label }}
        </button>
      </div>

      <button class="btn block" :disabled="!bill.items.length || busy" @click="doCheckout">结算</button>
      <button class="btn ghost block" :disabled="!bill.items.length || busy" @click="takeAway">拿走当前托盘商品，继续识别</button>
      <div class="foot-hint center">拿走当前托盘商品不会清空账单，后续识别会继续累积到当前账单；取消账单则作废本单重新开单</div>
    </div>

    <canvas ref="canvas" class="hidden-canvas"></canvas>
  </div>
</template>

<style scoped>
.checkout { display: grid; grid-template-columns: 2.4fr 1fr; gap: 16px; align-items: start; }
.panel { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; }
.panel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.panel-head h3 { margin: 0; font-size: 14px; }
.head-right { display: flex; align-items: center; gap: 8px; min-width: 0; }
.head-right .sub { margin-top: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cancel-bill { border: 1px solid var(--line); background: #fff; color: var(--red); border-radius: 6px; padding: 4px 8px; font-size: 11px; line-height: 1.2; cursor: pointer; white-space: nowrap; }
.cancel-bill:hover:not(:disabled) { background: #FFF1F0; border-color: #FFD4D4; }
.cancel-bill:disabled { opacity: .45; cursor: not-allowed; }
.pill { font-size: 11px; padding: 3px 10px; border-radius: 999px; background: var(--green-bg); color: var(--green); }
.pill.off { background: #F2F3F5; color: var(--sub); }
.tabs { display: flex; justify-content: center; gap: 4px; background: var(--bg); border-radius: 8px; padding: 3px; margin-bottom: 12px; }
.tab { border: none; background: transparent; padding: 6px 20px; border-radius: 6px; font-size: 12px; color: var(--sub); cursor: pointer; }
.tab.active { background: #fff; border: 1px solid var(--line); color: var(--ink); font-weight: 600; }
.cam { position: relative; height: 420px; background: #1c2026; border-radius: 10px; overflow: hidden; display: flex; align-items: center; justify-content: center; color: #8b94a3; }
.cam-video { width: 100%; height: 100%; object-fit: cover; }
.cam-video.hide { display: none; }
.cam-hint { text-align: center; font-size: 13px; line-height: 1.8; padding: 0 16px; }
.cam-hint .small { font-size: 11px; color: #6b7280; }
.corner { position: absolute; width: 18px; height: 18px; border: 2px solid #4a515c; }
.c1 { top: 12px; left: 12px; border-right: none; border-bottom: none; }
.c2 { top: 12px; right: 12px; border-left: none; border-bottom: none; }
.c3 { bottom: 12px; left: 12px; border-right: none; border-top: none; }
.c4 { bottom: 12px; right: 12px; border-left: none; border-top: none; }
.live { position: absolute; left: 14px; bottom: 12px; font-family: 'JetBrains Mono', monospace; font-size: 10px; background: rgba(0, 0, 0, .55); color: #d1d5db; padding: 2px 8px; border-radius: 4px; }

/* 上传图片模式 */
.dropzone { border: 1.5px dashed #CBD5E1; border-radius: 10px; height: 420px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; color: var(--sub); cursor: pointer; background: #FBFCFD; }
.dropzone.over { border-color: var(--green); background: var(--green-bg); }
.dz-icon { font-size: 22px; }
.dropzone .small { font-size: 11px; color: var(--muted); }
.img-frame { height: 420px; width: 100%; border-radius: 10px; overflow: hidden; background: #E9EBEF; display: flex; align-items: center; justify-content: center; }
.img-stage { position: relative; flex: 0 0 auto; }
.img { display: block; width: 100%; height: 100%; }
.dbox { position: absolute; border: 2px solid var(--green); border-radius: 4px; }
.dbox span { position: absolute; top: -18px; left: 0; background: var(--green); color: #fff; font-size: 10px; padding: 1px 6px; border-radius: 3px; white-space: nowrap; }

.actions { display: flex; gap: 10px; margin-top: 12px; }
.btn { border: 1px solid transparent; border-radius: 8px; padding: 7px 10px; font-size: 12px; font-weight: 500; background: var(--ink); color: #fff; cursor: pointer; }
.actions .btn { flex: 1; padding: 9px 12px; font-size: 13px; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.btn.ghost { background: #fff; color: var(--ink); border-color: var(--line); }
.btn.block { width: 100%; margin-top: 8px; padding: 7px 6px; font-size: 11.5px; white-space: nowrap; }
.banner { margin-top: 10px; font-size: 12px; padding: 9px 12px; border-radius: 8px; }
.banner.green { background: var(--green-bg); color: var(--green); border: 1px solid #C6F3DF; }
.banner.red { background: #FFF1F0; color: var(--red); border: 1px solid #FFD4D4; }
.auto-list { margin-top: 14px; }
.auto-head { font-size: 13px; font-weight: 600; margin-bottom: 6px; display: flex; justify-content: space-between; }
.auto-head .sub { font-weight: 400; font-size: 11px; color: var(--muted); }
.auto-row { display: flex; align-items: center; gap: 8px; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 13px; }
.check { color: var(--ink); }
.grow { flex: 1; }

.result-list { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.result { display: flex; align-items: center; gap: 10px; background: var(--bg); border-radius: 10px; padding: 12px; }
.thumb { width: 26px; height: 26px; border-radius: 6px; background: #EEF1F4; color: #8b94a3; display: flex; align-items: center; justify-content: center; font-size: 10px; flex: 0 0 auto; }
.result-info { flex: 1; min-width: 0; }
.name { font-size: 13px; font-weight: 600; }
.sub { font-size: 11px; color: var(--sub); margin-top: 2px; }
.chip { font-size: 11px; color: var(--green); background: var(--green-bg); padding: 4px 10px; border-radius: 999px; white-space: nowrap; }
.chip.miss { color: var(--sub); background: #F2F3F5; }
.msg { margin-top: 10px; font-size: 12px; color: #B45309; }
.foot-hint { font-size: 10px; color: var(--muted); margin-top: 6px; line-height: 1.4; }
.foot-hint.center { text-align: center; }

.row { display: flex; align-items: center; gap: 6px; padding: 8px 0; border-bottom: 1px solid var(--line); }
.row .info { flex: 1; min-width: 0; }
.row .name { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row .sub { font-size: 10px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.qty { display: inline-flex; align-items: center; justify-content: space-between; width: 62px; height: 24px; background: #F2F3F5; border-radius: 999px; padding: 0 4px; flex: 0 0 auto; }
.qty button { border: none; background: transparent; font-size: 13px; cursor: pointer; color: var(--ink); width: 18px; height: 18px; line-height: 1; }
.qty span { font-size: 11px; }
.subtotal { width: 48px; text-align: right; flex: 0 0 auto; }
.subtotal .label { display: none; }
.subtotal .mono { font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: block; }
.summary { padding: 8px 0 2px; font-size: 12px; }
.line { display: flex; justify-content: space-between; padding: 2px 0; color: var(--sub); }
.total { display: flex; justify-content: space-between; align-items: baseline; border-top: 1px solid var(--line); padding-top: 8px; margin-top: 6px; font-weight: 700; font-size: 13px; }
.total .big { font-size: 18px; }
.pay-label { font-size: 11px; color: var(--sub); margin-top: 10px; }
.payrow { display: flex; gap: 4px; margin: 6px 0 2px; }
.payrow button { flex: 1; border: 1px solid var(--line); background: #F7F8FA; border-radius: 8px; padding: 6px 0; font-size: 10.5px; cursor: pointer; color: var(--sub); white-space: nowrap; }
.payrow button.active { background: var(--ink); color: #fff; border-color: var(--ink); }
.empty { color: var(--muted); font-size: 12px; padding: 12px 0; text-align: center; }
.item-list { max-height: 260px; overflow-y: auto; padding-right: 6px; overscroll-behavior: contain; scrollbar-width: thin; scrollbar-color: #D5D9DF transparent; }
.item-list::-webkit-scrollbar { width: 6px; }
.item-list::-webkit-scrollbar-track { background: transparent; }
.item-list::-webkit-scrollbar-thumb { background: #D5D9DF; border-radius: 999px; }
.item-list::-webkit-scrollbar-thumb:hover { background: #B8BEC8; }
.item-list .row:last-child { border-bottom: none; }
.hidden-canvas { display: none; }
</style>
