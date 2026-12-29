<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import api, { getErrorMessage } from '../api'
import { toast } from '../composables/useToast'

const list = ref<any[]>([])
const total = ref(0)
const totalAmount = ref(0)
const page = ref(1)
const pageSize = 10
const jumpPage = ref('')
const keyword = ref('')
const startDate = ref('')
const endDate = ref('')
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

const PAY_LABEL: Record<string, string> = {
  wechat: '微信支付',
  alipay: '支付宝',
  cash: '现金',
}
function payLabel(v?: string | null) {
  return PAY_LABEL[v || ''] || '—'
}
function fmtTime(s?: string | null) {
  if (!s) return '—'
  return s.slice(0, 16)   // YYYY-MM-DD HH:mm
}
// 原生日期输入框的占位/格式随浏览器语言（这里显示成 yyyy/mm/日），改由外层中文文本展示
function fmtCnDate(s?: string) {
  if (!s) return ''
  const [y, m, d] = s.split('-')
  if (!y || !m || !d) return s
  return `${Number(y)}年${Number(m)}月${Number(d)}日`
}

async function load() {
  const seq = ++reqSeq
  loading.value = true
  try {
    const { data } = await api.get('/bills', {
      params: {
        keyword: keyword.value.trim(),
        start_date: startDate.value,
        end_date: endDate.value,
        page: page.value,
        page_size: pageSize,
      },
    })
    if (seq !== reqSeq) return
    const d = data.data || {}
    list.value = d.items || []
    total.value = d.total || 0
    totalAmount.value = d.total_amount || 0
  } catch (e: any) {
    if (seq !== reqSeq) return
    toast.error('加载失败：' + getErrorMessage(e, '请检查后端'))
  } finally {
    if (seq === reqSeq) loading.value = false
  }
}

function search() {
  if (startDate.value && endDate.value && startDate.value > endDate.value) {
    toast.error('开始日期不能晚于结束日期')
    return
  }
  page.value = 1
  load()
}

function resetFilters() {
  if (!keyword.value && !startDate.value && !endDate.value && page.value === 1) return
  keyword.value = ''
  startDate.value = ''
  endDate.value = ''
  jumpPage.value = ''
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

/* ---------- 账单明细浮窗 ---------- */
const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref<any>(null)

async function openDetail(row: any) {
  detailOpen.value = true
  detailLoading.value = true
  detail.value = { ...row, items: [] }
  try {
    const { data } = await api.get(`/bills/${row.id}`)
    const d = data.data || {}
    // 浮窗打开期间用户可能已关闭或切换到其他账单，仅保留最后一次请求结果
    if (!detailOpen.value || detail.value?.id !== row.id) return
    detail.value = { ...row, ...d }
  } catch (e: any) {
    if (detail.value?.id !== row.id) return
    detailOpen.value = false
    toast.error('加载账单明细失败：' + getErrorMessage(e))
  } finally {
    if (detail.value?.id === row.id) detailLoading.value = false
  }
}

function closeDetail() {
  detailOpen.value = false
  detail.value = null
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && detailOpen.value) closeDetail()
}

onMounted(() => {
  load()
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="history">
    <div class="panel">
      <div class="panel-head">
        <h3>历史账单</h3>
        <span class="sub">共 {{ total }} 笔 · 合计 <b class="mono">¥{{ totalAmount.toFixed(2) }}</b></span>
      </div>

      <div class="toolbar">
        <input v-model="keyword" class="input kw" placeholder="搜索账单号" @keyup.enter="search" />
        <label class="date-field" title="结算开始日期">
          <span class="date-text" :class="{ ph: !startDate }">{{ startDate ? fmtCnDate(startDate) : '年/月/日' }}</span>
          <svg class="cal-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"
               stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <rect x="3" y="5" width="18" height="16" rx="2" />
            <path d="M3 10h18" />
            <path d="M8 3v4M16 3v4" />
            <path d="M8 14h.01M12 14h.01M16 14h.01M8 17h.01M12 17h.01M16 17h.01" />
          </svg>
          <input v-model="startDate" class="date-native" type="date" aria-label="开始日期" />
        </label>
        <span class="tilde">至</span>
        <label class="date-field" title="结算结束日期">
          <span class="date-text" :class="{ ph: !endDate }">{{ endDate ? fmtCnDate(endDate) : '年/月/日' }}</span>
          <svg class="cal-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"
               stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <rect x="3" y="5" width="18" height="16" rx="2" />
            <path d="M3 10h18" />
            <path d="M8 3v4M16 3v4" />
            <path d="M8 14h.01M12 14h.01M16 14h.01M8 17h.01M12 17h.01M16 17h.01" />
          </svg>
          <input v-model="endDate" class="date-native" type="date" aria-label="结束日期" />
        </label>
        <button class="btn sm" @click="search">搜索</button>
        <button class="btn sm ghost" title="清空搜索与日期筛选" @click="resetFilters">重置</button>
      </div>

      <table class="tbl" :class="{ fetching: loading }">
        <colgroup>
          <col style="width: 17%" />
          <col style="width: 11%" />
          <col style="width: 8%" />
          <col style="width: 13%" />
          <col style="width: 18%" />
          <col style="width: 18%" />
          <col style="width: 15%" />
        </colgroup>
        <thead>
          <tr>
            <th>账单号</th><th>支付方式</th><th class="r">件数</th><th class="r">金额</th>
            <th>结算时间</th><th>下单时间</th><th class="ops-head">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading && !list.length"><td colspan="7" class="empty">加载中…</td></tr>
          <tr v-else-if="!list.length"><td colspan="7" class="empty">暂无历史账单</td></tr>
          <tr v-for="b in list" :key="b.id" class="clickable" @click="openDetail(b)">
            <td class="mono" :title="b.bill_no">#{{ b.bill_no }}</td>
            <td>{{ payLabel(b.payment_method) }}</td>
            <td class="mono r">{{ b.item_count }}</td>
            <td class="mono r strong">¥{{ b.total_amount.toFixed(2) }}</td>
            <td class="mono" :title="b.paid_at || ''">{{ fmtTime(b.paid_at) }}</td>
            <td class="mono" :title="b.created_at || ''">{{ fmtTime(b.created_at) }}</td>
            <td>
              <div class="ops">
                <button class="link" @click.stop="openDetail(b)">查看明细</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>

      <div class="pager">
        <span class="sub">共 {{ total }} 条记录</span>
        <div class="pager-btns">
          <button class="pg nav" :disabled="page <= 1" aria-label="上一页" @click="goPage(page - 1)">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor"
                 stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </button>
          <template v-for="(item, idx) in pagerItems" :key="idx">
            <button v-if="item.type === 'ellipsis'" class="pg ellipsis" :title="`跳转到第 ${item.target} 页`"
                    aria-label="更多页码" @click="goPage(item.target)">···</button>
            <button v-else class="pg" :class="{ active: item.page === page }"
                    @click="goPage(item.page)">{{ item.page }}</button>
          </template>
          <button class="pg nav" :disabled="page >= totalPages" aria-label="下一页" @click="goPage(page + 1)">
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

    <!-- 账单明细浮窗 -->
    <Teleport to="body">
      <div v-if="detailOpen && detail" class="modal-mask" @click.self="closeDetail">
        <div class="modal" role="dialog" aria-modal="true" aria-label="账单明细">
          <div class="modal-head">
            <div>
              <h3>账单明细 #{{ detail.bill_no }}</h3>
              <div class="sub">
                {{ payLabel(detail.payment_method) }} ·
                结算时间 <span class="mono">{{ fmtTime(detail.paid_at) }}</span>
              </div>
            </div>
            <button type="button" class="modal-close" aria-label="关闭" @click="closeDetail">×</button>
          </div>

          <div class="modal-body">
            <div v-if="detailLoading" class="empty">加载中…</div>
            <div v-else-if="!detail.items?.length" class="empty">该账单没有商品明细</div>
            <table v-else class="dtbl">
              <colgroup>
                <col />
                <col style="width: 76px" />
                <col style="width: 54px" />
                <col style="width: 84px" />
              </colgroup>
              <thead>
                <tr><th>商品</th><th class="r">单价</th><th class="r">数量</th><th class="r">小计</th></tr>
              </thead>
              <tbody>
                <tr v-for="it in detail.items" :key="it.id">
                  <td class="dname" :title="it.product_name">{{ it.product_name }}</td>
                  <td class="mono r">¥{{ it.unit_price.toFixed(2) }}</td>
                  <td class="mono r">×{{ it.quantity }}</td>
                  <td class="mono r">¥{{ it.subtotal.toFixed(2) }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="modal-foot">
            <div class="detail-total">
              <span>合计（{{ detail.item_count }} 件）</span>
              <span class="mono big">¥ {{ detail.total_amount.toFixed(2) }}</span>
            </div>
            <div class="modal-actions">
              <button class="btn" @click="closeDetail">关闭</button>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.history { display: block; }
.panel { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 18px; }
.panel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.panel-head h3 { margin: 0; font-size: 15px; }
.sub { font-size: 12px; color: var(--sub); }
.sub b { color: var(--ink); font-weight: 600; }
.toolbar { display: flex; gap: 8px; margin-bottom: 12px; align-items: center; flex-wrap: wrap; }
.input { width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font-size: 13px; outline: none; background: #fff; color: var(--ink); }
.input:focus { border-color: #c7cbd1; }
.toolbar .kw { flex: 1 1 180px; min-width: 0; }
.date-field {
  position: relative; flex: 0 0 150px; width: 150px; height: 34px;
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  border: 1px solid var(--line); border-radius: 8px; padding: 0 10px;
  background: #fff; font-size: 12px; cursor: pointer;
}
.date-field:focus-within { border-color: #c7cbd1; }
.date-text { white-space: nowrap; color: var(--ink); }
.date-text.ph { color: var(--muted); }
.cal-icon { color: var(--sub); flex: 0 0 auto; }
/* 原生 date input 透明覆盖整块：点击任意位置都弹出日期选择器，显示文案由外层中文文本负责 */
.date-native {
  position: absolute; inset: 0; width: 100%; height: 100%;
  opacity: 0; border: 0; padding: 0; margin: 0; cursor: pointer;
}
.date-native::-webkit-calendar-picker-indicator {
  position: absolute; inset: 0; width: 100%; height: 100%;
  margin: 0; padding: 0; cursor: pointer; opacity: 0;
}
.tilde { font-size: 12px; color: var(--sub); flex: 0 0 auto; }
.btn { border: 1px solid transparent; border-radius: 8px; padding: 9px 14px; font-size: 13px; font-weight: 500; background: var(--ink); color: #fff; cursor: pointer; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.btn.ghost { background: #fff; color: var(--ink); border-color: var(--line); }
.btn.sm { padding: 8px 14px; white-space: nowrap; }
.tbl { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 12.5px; }
.tbl th { text-align: left; background: #F7F8FA; color: var(--sub); font-weight: 500; padding: 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tbl td { padding: 9px 8px; border-bottom: 1px solid var(--line); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tbl.fetching tbody { opacity: .55; pointer-events: none; transition: opacity .15s ease; }
.tbl .r { text-align: right; }
.tbl .strong { font-weight: 600; }
.tbl tr.clickable { cursor: pointer; }
.tbl tr.clickable:hover td { background: #FAFBFC; }
.empty { text-align: center; color: var(--muted); padding: 20px 0; }
.link { border: none; background: none; color: var(--ink); text-decoration: underline; cursor: pointer; font-size: 12.5px; }
.ops { display: flex; align-items: center; justify-content: flex-end; white-space: nowrap; }
.tbl .ops-head { text-align: right; }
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

/* 账单明细浮窗 */
.modal-mask {
  position: fixed; inset: 0; z-index: 100;
  background: rgba(17, 19, 24, .38);
  display: flex; align-items: center; justify-content: center;
  padding: 24px;
}
.modal {
  width: 520px; max-width: 100%; max-height: 90vh;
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
.modal-body { flex: 1 1 auto; min-height: 0; padding: 14px 20px 6px; overflow-y: auto; }
.modal-foot {
  flex: 0 0 auto;
  padding: 12px 20px 16px; border-top: 1px solid var(--line);
  display: flex; flex-direction: column; gap: 10px;
}
.modal-actions { display: flex; gap: 10px; }
.modal-actions .btn { flex: 1; }
.dtbl { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 12.5px; }
.dtbl th { text-align: left; font-weight: 500; color: var(--sub); background: #F7F8FA; padding: 8px; }
.dtbl td { padding: 8px; border-bottom: 1px solid var(--line); }
.dtbl tr:last-child td { border-bottom: none; }
.dtbl .r { text-align: right; }
.dtbl .dname { max-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.detail-total { display: flex; justify-content: space-between; align-items: baseline; font-weight: 700; font-size: 13px; }
.detail-total .big { font-size: 18px; }
</style>
