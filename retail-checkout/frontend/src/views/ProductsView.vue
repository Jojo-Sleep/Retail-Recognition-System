<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import api, { getErrorMessage } from '../api'
import { toast } from '../composables/useToast'

const list = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const keyword = ref('')
const category = ref('')
const categories = ref<string[]>([])
const loading = ref(false)
let reqSeq = 0

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

const modalOpen = ref(false)
const nameInput = ref<HTMLInputElement>()
const editingId = ref<number | null>(null)
const form = ref({ name: '', barcode: '', category: '', sale_price: 0, cost_price: 0, stock_in: 0 })
const saving = ref(false)
const formErr = ref('')

const deleteTarget = ref<any>(null)
const deleteBusy = ref(false)

async function load() {
  const seq = ++reqSeq
  loading.value = true
  try {
    const { data } = await api.get('/products', {
      params: { keyword: keyword.value, category: category.value, page: page.value, page_size: pageSize },
    })
    if (seq !== reqSeq) return   // 丢弃过期响应，避免旧结果覆盖新搜索
    list.value = data.data.items || []
    total.value = data.data.total || 0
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
  page.value = 1
  load()
}

function goPage(p: number) {
  if (p < 1 || p > totalPages.value) return
  page.value = p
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
        <button class="btn sm ghost" @click="openCreate">＋ 新增商品</button>
      </div>

      <table class="tbl">
        <thead>
          <tr>
            <th>商品名称</th><th>条码</th><th>分类</th>
            <th class="r">售价</th><th class="r">进货价</th><th class="r">入库/已售</th><th class="ops-head">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading"><td colspan="7" class="empty">加载中…</td></tr>
          <tr v-else-if="!list.length"><td colspan="7" class="empty">没有匹配的商品</td></tr>
          <tr v-for="p in list" :key="p.id" :class="{ editing: editingId === p.id }">
            <td>{{ p.name }}</td>
            <td class="mono">{{ p.barcode || '—' }}</td>
            <td>{{ p.category || '—' }}</td>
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
        <span class="sub">第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条</span>
        <div class="pager-btns">
          <button class="pg" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
          <button class="pg" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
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
.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tbl th { text-align: left; background: #F7F8FA; color: var(--sub); font-weight: 500; padding: 8px; white-space: nowrap; }
.tbl td { padding: 9px 8px; border-bottom: 1px solid var(--line); }
.tbl .r { text-align: right; }
.tbl tr.editing td { background: var(--green-bg); }
.empty { text-align: center; color: var(--muted); padding: 20px 0; }
.link { border: none; background: none; color: var(--ink); text-decoration: underline; cursor: pointer; font-size: 12.5px; }
.ops { display: flex; align-items: center; justify-content: flex-end; gap: 16px; white-space: nowrap; }
.tbl .ops-head { text-align: right; width: 120px; }
.icon-btn {
  width: 26px; height: 26px; padding: 0;
  border: none; background: transparent; border-radius: 6px;
  display: inline-flex; align-items: center; justify-content: center;
  color: var(--muted); cursor: pointer;
}
.icon-btn.danger:hover { background: #FFF1F0; color: var(--red); }
.pager { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
.pager-btns { display: flex; gap: 6px; }
.pg { border: 1px solid var(--line); background: #fff; border-radius: 6px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
.pg:disabled { opacity: .4; cursor: not-allowed; }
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
