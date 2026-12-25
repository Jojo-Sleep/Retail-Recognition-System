<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import api, { getErrorMessage } from '../api'
import { toast } from '../composables/useToast'

const list = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const jumpPage = ref('')
const keyword = ref('')
const category = ref('')
const categories = ref<string[]>([])
const loading = ref(false)
let reqSeq = 0

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

// 分页按钮序列：首尾始终显示，中间按当前页展示邻近页码；省略号可点击快速跳页
type PageItem = { type: 'page'; page: number } | { type: 'ellipsis'; target: number }
const pagerItems = computed<PageItem[]>(() => {
  const totalP = totalPages.value
  const cur = page.value
  const pageItem = (p: number): PageItem => ({ type: 'page', page: p })
  const ellipsis = (target: number): PageItem => ({ type: 'ellipsis', target })
  if (totalP <= 7) return Array.from({ length: totalP }, (_, i) => pageItem(i + 1))
  if (cur <= 4) {
    return [1, 2, 3, 4, 5, 6].map(pageItem)
      .concat(ellipsis(Math.min(totalP - 1, Math.max(7, cur + 5))), pageItem(totalP))
  }
  if (cur >= totalP - 3) {
    return [pageItem(1), ellipsis(Math.max(2, Math.min(totalP - 6, cur - 5)))]
      .concat([totalP - 5, totalP - 4, totalP - 3, totalP - 2, totalP - 1, totalP].map(pageItem))
  }
  return [pageItem(1), ellipsis(Math.max(2, cur - 5))]
    .concat([cur - 2, cur - 1, cur, cur + 1, cur + 2].map(pageItem))
    .concat(ellipsis(Math.min(totalP - 1, cur + 5)), pageItem(totalP))
})

const modalOpen = ref(false)
const nameInput = ref<HTMLInputElement>()
const editingId = ref<number | null>(null)
const form = ref({ name: '', barcode: '', category: '', sale_price: 0, cost_price: 0, stock_in: 0 })
const saving = ref(false)
const formErr = ref('')

const deleteTarget = ref<any>(null)
const deleteBusy = ref(false)

type CacheEntry = { items: any[]; total: number }
const pageCache = new Map<string, CacheEntry>()
const inflight = new Map<string, Promise<CacheEntry>>()
let cacheEpoch = 0

function makeKey(kw: string, cat: string, p: number) {
  return `${kw}\u0000${cat}\u0000${p}\u0000${pageSize}`
}

function clearPageCache() {
  cacheEpoch++
  pageCache.clear()
  inflight.clear()
}

function fetchPage(kw: string, cat: string, p: number, force = false): Promise<CacheEntry> {
  const key = makeKey(kw, cat, p)
  if (!force) {
    const cached = pageCache.get(key)
    if (cached) return Promise.resolve(cached)
    const pending = inflight.get(key)
    if (pending) return pending
  }
  const epoch = cacheEpoch
  const promise = api.get('/products', {
    params: { keyword: kw, category: cat, page: p, page_size: pageSize },
  }).then(({ data }) => {
    const entry: CacheEntry = { items: data.data.items || [], total: data.data.total || 0 }
    if (epoch === cacheEpoch) pageCache.set(key, entry)
    return entry
  }).finally(() => {
    if (inflight.get(key) === promise) inflight.delete(key)
  })
  inflight.set(key, promise)
  return promise
}

// 后台预取相邻页，翻页时直接命中缓存
function prefetchAround(kw: string, cat: string, center: number, totalCount: number) {
  const totalP = Math.max(1, Math.ceil(totalCount / pageSize))
  for (const p of [center - 1, center + 1]) {
    if (p < 1 || p > totalP) continue
    const key = makeKey(kw, cat, p)
    if (pageCache.has(key) || inflight.has(key)) continue
    fetchPage(kw, cat, p).catch(() => {})
  }
}

function prefetchPage(p: number) {
  if (p < 1 || p > totalPages.value) return
  const kw = keyword.value
  const cat = category.value
  const key = makeKey(kw, cat, p)
  if (pageCache.has(key) || inflight.has(key)) return
  fetchPage(kw, cat, p).catch(() => {})
}

async function load(force = false) {
  const seq = ++reqSeq
  const targetPage = page.value
  const kw = keyword.value
  const cat = category.value
  const key = makeKey(kw, cat, targetPage)
  const cached = !force ? pageCache.get(key) : undefined
  if (cached) {
    list.value = cached.items
    total.value = cached.total
    loading.value = false
    prefetchAround(kw, cat, targetPage, cached.total)
    return
  }
  loading.value = true
  try {
    const entry = await fetchPage(kw, cat, targetPage, force)
    if (seq !== reqSeq) return   // 丢弃过期响应，避免旧结果覆盖新搜索
    list.value = entry.items
    total.value = entry.total
    prefetchAround(kw, cat, targetPage, entry.total)
  } catch (e: any) {
    if (seq !== reqSeq) return
    toast.error('加载失败：' + getErrorMessage(e, '请检查后端'))
  } finally {
    if (seq === reqSeq) loading.value = false
  }
}

async function loadCategories(): Promise<boolean> {
  try {
    const { data } = await api.get('/products/categories')
    categories.value = data.data || []
    // 当前筛选的分类已无商品（如删掉该分类最后一件）时，回到「全部分类」
    if (category.value && !categories.value.includes(category.value)) {
      category.value = ''
      return true
    }
  } catch {
    categories.value = []
  }
  return false
}

function search() {
  clearPageCache()
  page.value = 1
  load()
}

function resetFilters() {
  if (!keyword.value && !category.value && page.value === 1) return
  keyword.value = ''
  category.value = ''
  jumpPage.value = ''
  clearPageCache()
  page.value = 1
  load()
}

function goPage(p: number) {
  if (p < 1 || p > totalPages.value || p === page.value) return
  page.value = p
  load()
}

function jumpToPage() {
  const raw = jumpPage.value.trim()
  const n = Number(raw)
  if (!raw || !Number.isInteger(n) || n < 1 || n > totalPages.value) {
    toast.error(`请输入 1–${totalPages.value} 之间的页码`)
    return
  }
  jumpPage.value = ''
  if (n === page.value) return
  page.value = n
  load()
}

function resetForm() {
  editingId.value = null
  form.value = { name: '', barcode: '', category: '', sale_price: 0, cost_price: 0, stock_in: 0 }
  formErr.value = ''
}

function openCreate() {
  resetForm()
  modalOpen.value = true
  nextTick(() => nameInput.value?.focus())
}

function editProduct(p: any) {
  editingId.value = p.id
  form.value = {
    name: p.name,
    barcode: p.barcode || '',
    category: p.category || '',
    sale_price: p.sale_price,
    cost_price: p.cost_price,
    stock_in: p.stock_in,
  }
  formErr.value = ''
  modalOpen.value = true
  nextTick(() => nameInput.value?.focus())
}

function closeModal() {
  if (saving.value) return
  modalOpen.value = false
  resetForm()
}

function askDelete(p: any) {
  deleteTarget.value = p
}

function cancelDelete() {
  if (deleteBusy.value) return
  deleteTarget.value = null
}

async function confirmDelete() {
  if (!deleteTarget.value || deleteBusy.value) return
  const target = deleteTarget.value
  deleteBusy.value = true
  try {
    await api.delete(`/products/${target.id}`)
    deleteTarget.value = null
    toast.success(`商品「${target.name}」已删除`)
    // 当前页删空时自动回退上一页
    if (list.value.length === 1 && page.value > 1) page.value -= 1
    // 先刷新分类：若该分类已空会自动切回「全部分类」，再按新条件加载列表
    const categoryReset = await loadCategories()
    if (categoryReset) page.value = 1
    clearPageCache()
    await load()
  } catch (e: any) {
    toast.error('删除失败：' + getErrorMessage(e))
  } finally {
    deleteBusy.value = false
  }
}

function onKeydown(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  if (modalOpen.value) closeModal()
  else if (deleteTarget.value) cancelDelete()
}

async function save() {
  if (!form.value.name.trim()) {
    formErr.value = '请填写商品名称'
    return
  }
  saving.value = true
  formErr.value = ''
  const payload = {
    name: form.value.name.trim(),
    barcode: form.value.barcode.trim() || null,
    category: form.value.category.trim() || null,
    sale_price: Number(form.value.sale_price) || 0,
    cost_price: Number(form.value.cost_price) || 0,
    stock_in: Number(form.value.stock_in) || 0,
  }
  try {
    if (editingId.value) {
      await api.put(`/products/${editingId.value}`, payload)
      toast.success('商品已更新')
    } else {
      await api.post('/products', payload)
      toast.success('商品已新增')
    }
    modalOpen.value = false
    resetForm()
    const categoryReset = await loadCategories()
    if (categoryReset) page.value = 1
    clearPageCache()
    await load()
  } catch (e: any) {
    toast.error('保存失败：' + getErrorMessage(e))
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  load()
  loadCategories()
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="products">
    <!-- 左：商品列表 -->
    <div class="panel">
      <div class="panel-head">
        <h3>商品列表</h3>
        <span class="sub">共 {{ total }} 件商品</span>
      </div>

      <div class="toolbar">
        <input v-model="keyword" class="input" placeholder="搜索商品名称或条码" @keyup.enter="search" />
        <select v-model="category" class="input select" @change="search">
          <option value="">全部分类</option>
          <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
        </select>
        <button class="btn sm" @click="search">搜索</button>
        <button class="btn sm ghost" title="清空搜索与分类筛选" @click="resetFilters">重置</button>
        <button class="btn sm ghost" @click="openCreate">＋ 新增商品</button>
      </div>

      <table class="tbl" :class="{ fetching: loading }">
        <colgroup>
          <col style="width: 30%" />
          <col style="width: 16%" />
          <col style="width: 10%" />
          <col style="width: 10%" />
          <col style="width: 10%" />
          <col style="width: 11%" />
          <col style="width: 13%" />
        </colgroup>
        <thead>
          <tr>
            <th>商品名称</th><th>条码</th><th>分类</th>
            <th class="r">售价</th><th class="r">进货价</th><th class="r">入库/已售</th><th class="ops-head">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading && !list.length"><td colspan="7" class="empty">加载中…</td></tr>
          <tr v-else-if="!list.length"><td colspan="7" class="empty">没有匹配的商品</td></tr>
          <tr v-for="p in list" :key="p.id" :class="{ editing: editingId === p.id }">
            <td :title="p.name">{{ p.name }}</td>
            <td class="mono" :title="p.barcode || ''">{{ p.barcode || '—' }}</td>
            <td :title="p.category || ''">{{ p.category || '—' }}</td>
            <td class="mono r">¥{{ p.sale_price.toFixed(2) }}</td>
            <td class="mono r">¥{{ p.cost_price.toFixed(2) }}</td>
            <td class="mono r">{{ p.stock_in }} / {{ p.sold }}</td>
            <td>
              <div class="ops">
                <button class="link" @click="editProduct(p)">编辑</button>
                <button class="icon-btn danger" title="删除商品" aria-label="删除商品" @click="askDelete(p)">
                  <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"
                       stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M3 6h18" />
                    <path d="M8 6V4h8v2" />
                    <path d="M19 6l-1 14H6L5 6" />
                    <path d="M10 11v5" />
                    <path d="M14 11v5" />
                  </svg>
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>

      <div class="pager">
        <span class="sub">共 {{ total }} 条记录</span>
        <div class="pager-btns">
          <button class="pg nav" :disabled="page <= 1" aria-label="上一页"
                  @mouseenter="prefetchPage(page - 1)" @click="goPage(page - 1)">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor"
                 stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </button>
          <template v-for="(item, idx) in pagerItems" :key="idx">
            <button v-if="item.type === 'ellipsis'" class="pg ellipsis" :title="`跳转到第 ${item.target} 页`"
                    aria-label="更多页码" @mouseenter="prefetchPage(item.target)" @click="goPage(item.target)">···</button>
            <button v-else class="pg" :class="{ active: item.page === page }"
                    @mouseenter="prefetchPage(item.page)" @click="goPage(item.page)">{{ item.page }}</button>
          </template>
          <button class="pg nav" :disabled="page >= totalPages" aria-label="下一页"
                  @mouseenter="prefetchPage(page + 1)" @click="goPage(page + 1)">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor"
                 stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M9 18l6-6-6-6" />
            </svg>
          </button>
          <span class="jump-box">
            前往
            <input v-model="jumpPage" class="pg-input" type="text" inputmode="numeric"
                   placeholder="页码" aria-label="跳转到指定页" title="输入页码后按回车跳转" @keyup.enter="jumpToPage" />
            页
          </span>
        </div>
      </div>
    </div>

    <!-- 新增 / 编辑商品浮窗 -->
    <Teleport to="body">
      <div v-if="modalOpen" class="modal-mask" @click.self="closeModal">
        <div class="modal" role="dialog" aria-modal="true"
             :aria-label="editingId ? '编辑商品' : '新增商品'">
          <div class="modal-head">
            <div>
              <h3>{{ editingId ? '编辑商品' : '新增商品' }}</h3>
              <div class="sub">录入商品自动加入识别库与价格库</div>
            </div>
            <button type="button" class="modal-close" aria-label="关闭" @click="closeModal">×</button>
          </div>

          <div class="modal-body">
            <div class="field"><label>商品名称</label><input ref="nameInput" v-model="form.name" class="input" placeholder="如：农夫山泉饮用天然水" /></div>
            <div class="field"><label>商品条码</label><input v-model="form.barcode" class="input" placeholder="扫码或手动输入" /></div>
            <div class="field"><label>商品分类</label><input v-model="form.category" class="input" placeholder="饮料 / 食品 / 零食" /></div>
            <div class="field-row">
              <div class="field"><label>销售单价</label><input v-model.number="form.sale_price" type="number" min="0" step="0.01" class="input" /></div>
              <div class="field"><label>进货价</label><input v-model.number="form.cost_price" type="number" min="0" step="0.01" class="input" /></div>
            </div>
            <div class="field"><label>入库数量</label><input v-model.number="form.stock_in" type="number" min="0" step="1" class="input" /></div>

            <div v-if="formErr" class="banner red">{{ formErr }}</div>
          </div>

          <div class="modal-foot">
            <div class="foot-hint">单价与进货价用于自动计算利润</div>
            <div class="modal-actions">
              <button class="btn ghost" :disabled="saving" @click="closeModal">取消</button>
              <button class="btn" :disabled="saving" @click="save">{{ saving ? '保存中…' : '保存商品' }}</button>
            </div>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- 删除商品确认浮窗 -->
    <Teleport to="body">
      <div v-if="deleteTarget" class="modal-mask" @click.self="cancelDelete">
        <div class="modal modal-sm" role="dialog" aria-modal="true" aria-label="删除商品">
          <div class="modal-head">
            <div>
              <h3>删除商品</h3>
              <div class="sub">删除后不可恢复，请谨慎操作</div>
            </div>
            <button type="button" class="modal-close" aria-label="关闭" @click="cancelDelete">×</button>
          </div>

          <div class="modal-body">
            <div class="delete-text">确定删除商品「{{ deleteTarget.name }}」吗？</div>
            <div v-if="deleteTarget.barcode" class="sub">条码：<span class="mono">{{ deleteTarget.barcode }}</span></div>
          </div>

          <div class="modal-foot">
            <div class="modal-actions">
              <button class="btn ghost" :disabled="deleteBusy" @click="cancelDelete">取消</button>
              <button class="btn danger" :disabled="deleteBusy" @click="confirmDelete">
                {{ deleteBusy ? '删除中…' : '删除商品' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.products { display: block; }
.panel { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 18px; }
.panel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.panel-head h3 { margin: 0; font-size: 15px; }
.sub { font-size: 12px; color: var(--sub); }
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; }
.input { width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font-size: 13px; outline: none; background: #fff; color: var(--ink); }
.input:focus { border-color: #c7cbd1; }
.toolbar .input { flex: 1; min-width: 0; }
.toolbar .select { flex: 0 0 108px; width: 108px; }
.btn { border: 1px solid transparent; border-radius: 8px; padding: 9px 14px; font-size: 13px; font-weight: 500; background: var(--ink); color: #fff; cursor: pointer; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.btn.ghost { background: #fff; color: var(--ink); border-color: var(--line); }
.btn.sm { padding: 8px 14px; white-space: nowrap; }
.btn.block { width: 100%; margin-top: 10px; }
.tbl { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 12.5px; }
.tbl th { text-align: left; background: #F7F8FA; color: var(--sub); font-weight: 500; padding: 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tbl td { padding: 9px 8px; border-bottom: 1px solid var(--line); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tbl.fetching tbody { opacity: .55; pointer-events: none; transition: opacity .15s ease; }
.tbl .r { text-align: right; }
.tbl tr.editing td { background: var(--green-bg); }
.empty { text-align: center; color: var(--muted); padding: 20px 0; }
.link { border: none; background: none; color: var(--ink); text-decoration: underline; cursor: pointer; font-size: 12.5px; }
.ops { display: flex; align-items: center; justify-content: flex-end; gap: 16px; white-space: nowrap; }
.tbl .ops-head { text-align: right; }
.icon-btn {
  width: 26px; height: 26px; padding: 0;
  border: none; background: transparent; border-radius: 6px;
  display: inline-flex; align-items: center; justify-content: center;
  color: var(--muted); cursor: pointer;
}
.icon-btn.danger:hover { background: #FFF1F0; color: var(--red); }
.pager { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 12px; flex-wrap: wrap; }
.pager-btns { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.pg {
  min-width: 30px; height: 30px; padding: 0 9px;
  border: 1px solid transparent; background: #F3F4F6; border-radius: 8px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 12.5px; color: var(--ink); cursor: pointer;
  transition: background .15s, color .15s;
}
.pg:hover:not(:disabled):not(.active) { background: #E7E9ED; }
.pg.active { background: var(--ink); color: #fff; font-weight: 600; }
.pg:disabled { opacity: .35; cursor: not-allowed; }
.pg.nav { padding: 0; }
.pg.ellipsis { padding: 0 6px; color: var(--sub); font-size: 11px; letter-spacing: 1px; }
.pg.ellipsis:hover { color: var(--ink); }
.jump-box { display: flex; align-items: center; gap: 6px; margin-left: 8px; font-size: 12px; color: var(--sub); white-space: nowrap; }
.pg-input {
  width: 56px; height: 30px; border: 1px solid var(--line); border-radius: 8px;
  padding: 5px 6px; font-size: 12px; text-align: center; color: var(--ink);
  background: #fff; outline: none;
}
.pg-input:focus { border-color: #c7cbd1; }
.field { margin-bottom: 11px; }
.field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.field label { display: block; font-size: 11px; color: var(--sub); margin-bottom: 4px; }
.banner { margin-top: 10px; font-size: 12px; padding: 9px 12px; border-radius: 8px; }
.banner.green { background: var(--green-bg); color: var(--green); border: 1px solid #C6F3DF; }
.banner.red { background: #FFF1F0; color: var(--red); border: 1px solid #FFD4D4; }
.foot-hint { font-size: 11px; color: var(--muted); text-align: center; }

/* 新增 / 编辑商品浮窗 */
.modal-mask {
  position: fixed; inset: 0; z-index: 100;
  background: rgba(17, 19, 24, .38);
  display: flex; align-items: center; justify-content: center;
  padding: 24px;
}
.modal {
  width: 480px; max-width: 100%; max-height: 90vh;
  background: #fff; border: 1px solid var(--line); border-radius: 14px;
  box-shadow: 0 16px 48px rgba(17, 19, 24, .18);
  display: flex; flex-direction: column; overflow: hidden;
}
.modal-head {
  flex: 0 0 auto;
  display: flex; justify-content: space-between; align-items: flex-start; gap: 12px;
  padding: 18px 20px 14px; border-bottom: 1px solid var(--line);
}
.modal-head h3 { margin: 0 0 4px; font-size: 16px; }
.modal-close {
  width: 28px; height: 28px; flex: 0 0 auto;
  border: none; background: transparent; border-radius: 6px;
  color: var(--sub); font-size: 20px; line-height: 1; cursor: pointer;
}
.modal-close:hover { background: var(--bg); color: var(--ink); }
.modal-body { flex: 1 1 auto; min-height: 0; padding: 16px 20px 6px; overflow-y: auto; }
.modal-body .banner { margin-top: 0; margin-bottom: 12px; }
.modal-foot {
  flex: 0 0 auto;
  padding: 12px 20px 16px; border-top: 1px solid var(--line);
  display: flex; flex-direction: column; gap: 10px;
}
.modal-actions { display: flex; gap: 10px; }
.modal-actions .btn { flex: 1; }
.btn.danger { background: var(--red); color: #fff; }
.btn.danger:hover:not(:disabled) { filter: brightness(.95); }
.modal-sm { width: 400px; }
.delete-text { font-size: 13px; line-height: 1.7; margin: 4px 0 6px; color: var(--ink); word-break: break-all; }
.modal-sm .banner { margin-top: 10px; }
</style>
