<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import api from '../api'

const list = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const keyword = ref('')
const category = ref('')
const loading = ref(false)
const err = ref('')
const info = ref('')

const CATEGORIES = ['饮料', '食品', '零食']

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

const editingId = ref<number | null>(null)
const form = ref({ name: '', barcode: '', category: '', sale_price: 0, cost_price: 0, stock_in: 0 })
const saving = ref(false)
const formErr = ref('')

async function load() {
  loading.value = true
  err.value = ''
  try {
    const { data } = await api.get('/products', {
      params: { keyword: keyword.value, category: category.value, page: page.value, page_size: pageSize },
    })
    list.value = data.data.items || []
    total.value = data.data.total || 0
  } catch (e: any) {
    err.value = '加载失败：' + (e?.message || '请检查后端')
  } finally {
    loading.value = false
  }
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
  info.value = ''
}

async function save() {
  if (!form.value.name.trim()) {
    formErr.value = '请填写商品名称'
    return
  }
  saving.value = true
  formErr.value = ''
  info.value = ''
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
      info.value = '商品已更新'
    } else {
      await api.post('/products', payload)
      info.value = '商品已新增'
    }
    resetForm()
    await load()
  } catch (e: any) {
    formErr.value = '保存失败：' + (e?.response?.data?.message || e?.message || '请重试')
  } finally {
    saving.value = false
  }
}

onMounted(load)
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
          <option v-for="c in CATEGORIES" :key="c" :value="c">{{ c }}</option>
        </select>
        <button class="btn sm" @click="search">搜索</button>
        <button class="btn sm ghost" @click="resetForm">＋ 新增商品</button>
      </div>

      <div v-if="err" class="banner red">{{ err }}</div>
      <div v-if="info" class="banner green">✓ {{ info }}</div>

      <table class="tbl">
        <thead>
          <tr>
            <th>商品名称</th><th>条码</th><th>分类</th>
            <th class="r">售价</th><th class="r">进货价</th><th class="r">入库/已售</th><th>操作</th>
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
            <td><button class="link" @click="editProduct(p)">编辑</button></td>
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

    <!-- 右：新增 / 编辑表单 -->
    <div class="panel">
      <div class="panel-head">
        <h3>{{ editingId ? '编辑商品' : '新增商品' }}</h3>
      </div>
      <div class="sub" style="margin-bottom:10px">录入商品自动加入识别库与价格库</div>

      <div class="field"><label>商品名称</label><input v-model="form.name" class="input" placeholder="如：农夫山泉饮用天然水" /></div>
      <div class="field"><label>商品条码</label><input v-model="form.barcode" class="input" placeholder="扫码或手动输入" /></div>
      <div class="field"><label>商品分类</label><input v-model="form.category" class="input" placeholder="饮料 / 食品 / 零食" /></div>
      <div class="field"><label>销售单价</label><input v-model.number="form.sale_price" type="number" min="0" step="0.01" class="input" /></div>
      <div class="field"><label>进货价</label><input v-model.number="form.cost_price" type="number" min="0" step="0.01" class="input" /></div>
      <div class="field"><label>入库数量</label><input v-model.number="form.stock_in" type="number" min="0" step="1" class="input" /></div>

      <div v-if="formErr" class="banner red">{{ formErr }}</div>

      <button class="btn block" :disabled="saving" @click="save">{{ saving ? '保存中…' : '保存商品' }}</button>
      <button class="btn ghost block" @click="resetForm">取消</button>
      <div class="foot-hint">单价与进货价用于自动计算利润</div>
    </div>
  </div>
</template>

<style scoped>
.products { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; align-items: start; }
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
.pager { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
.pager-btns { display: flex; gap: 6px; }
.pg { border: 1px solid var(--line); background: #fff; border-radius: 6px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
.pg:disabled { opacity: .4; cursor: not-allowed; }
.field { margin-bottom: 11px; }
.field label { display: block; font-size: 11px; color: var(--sub); margin-bottom: 4px; }
.banner { margin-top: 10px; font-size: 12px; padding: 9px 12px; border-radius: 8px; }
.banner.green { background: var(--green-bg); color: var(--green); border: 1px solid #C6F3DF; }
.banner.red { background: #FFF1F0; color: var(--red); border: 1px solid #FFD4D4; }
.foot-hint { font-size: 11px; color: var(--muted); margin-top: 10px; text-align: center; }
</style>
