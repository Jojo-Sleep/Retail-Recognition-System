<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import api, { getErrorMessage } from '../api'

const PERIODS = [
  { value: 'today', label: '今日' },
  { value: 'week', label: '本周' },
  { value: 'month', label: '本月' },
  { value: 'year', label: '本年' },
]
type Growth = { sales: number | null; cost: number | null; profit: number | null }

const period = ref('today')
const summary = ref({
  sales: 0, cost: 0, profit: 0, margin: 0,
  growth: { sales: null, cost: null, profit: null } as Growth,
  margin_change: null as number | null,
})
const trend = ref<any[]>([])
const profit = ref({ today: 0, week: 0, month: 0, year: 0 })
const ranking = ref<any[]>([])
const loading = ref(false)
const err = ref('')
let reqSeq = 0

const currentLabel = computed(() => PERIODS.find(p => p.value === period.value)?.label || '')
const maxSales = computed(() => Math.max(...trend.value.map(t => t.sales), 1))

function barHeight(v: number) {
  return Math.max(4, Math.round(v / maxSales.value * 100)) + '%'
}

function fmtGrowth(v?: number | null) {
  if (v === null || v === undefined) return '环比 —'
  return `环比 ${v >= 0 ? '+' : ''}${v.toFixed(1)}%`
}
function fmtMarginChange(v?: number | null) {
  if (v === null || v === undefined) return '环比 —'
  return `环比 ${v >= 0 ? '+' : ''}${v.toFixed(1)}pp`
}
function deltaClass(v?: number | null) {
  if (v === null || v === undefined) return ''
  return v >= 0 ? 'up' : 'down'
}

async function load() {
  const seq = ++reqSeq
  loading.value = true
  err.value = ''
  try {
    const [s, t, p, r] = await Promise.all([
      api.get('/reports/summary', { params: { period: period.value } }),
      api.get('/reports/trend', { params: { period: period.value } }),
      api.get('/reports/profit'),
      api.get('/reports/ranking', { params: { period: period.value } }),
    ])
    if (seq !== reqSeq) return   // 丢弃过期响应，避免切换周期时旧数据覆盖新数据
    const d = s.data.data || {}
    summary.value = {
      sales: d.sales ?? 0, cost: d.cost ?? 0, profit: d.profit ?? 0, margin: d.margin ?? 0,
      growth: d.growth ?? { sales: null, cost: null, profit: null },
      margin_change: d.margin_change ?? null,
    }
    trend.value = t.data.data || []
    profit.value = p.data.data
    ranking.value = r.data.data || []
  } catch (e: any) {
    if (seq !== reqSeq) return
    err.value = '加载失败：' + getErrorMessage(e, '请检查后端')
  } finally {
    if (seq === reqSeq) loading.value = false
  }
}

function setPeriod(p: string) {
  period.value = p
  load()
}

onMounted(load)
</script>

<template>
  <div class="reports">
    <div class="head-row">
      <h3>经营报表</h3>
      <div class="tabs">
        <button v-for="t in PERIODS" :key="t.value" class="tab"
                :class="{ active: period === t.value }" @click="setPeriod(t.value)">
          {{ t.label }}
        </button>
      </div>
    </div>

    <div v-if="err" class="banner red">{{ err }}</div>

    <!-- KPI -->
    <div class="kpi">
      <div class="k">
        <span>销售额</span><b class="mono">¥ {{ summary.sales.toFixed(2) }}</b>
        <em class="mono" :class="deltaClass(summary.growth.sales)">{{ fmtGrowth(summary.growth.sales) }}</em>
      </div>
      <div class="k">
        <span>销售成本</span><b class="mono">¥ {{ summary.cost.toFixed(2) }}</b>
        <em class="mono" :class="deltaClass(summary.growth.cost)">{{ fmtGrowth(summary.growth.cost) }}</em>
      </div>
      <div class="k">
        <span>毛利润</span><b class="mono">¥ {{ summary.profit.toFixed(2) }}</b>
        <em class="mono" :class="deltaClass(summary.growth.profit)">{{ fmtGrowth(summary.growth.profit) }}</em>
      </div>
      <div class="k">
        <span>毛利率</span><b class="mono">{{ summary.margin.toFixed(1) }}%</b>
        <em class="mono" :class="deltaClass(summary.margin_change)">{{ fmtMarginChange(summary.margin_change) }}</em>
      </div>
    </div>

    <div class="two">
      <!-- 销售趋势柱状图 -->
      <div class="panel">
        <div class="panel-head"><h3>{{ currentLabel }}销售趋势</h3></div>
        <div v-if="loading" class="empty">加载中…</div>
        <div v-else-if="!trend.length" class="empty">暂无销售数据</div>
        <div v-else class="chart">
          <div v-for="(t, i) in trend" :key="i" class="bar-wrap">
            <div class="bar" :style="{ height: barHeight(t.sales) }" :title="'¥' + t.sales.toFixed(2)"></div>
            <div class="bar-label">{{ t.label }}</div>
          </div>
        </div>
      </div>

      <!-- 利润统计 -->
      <div class="panel">
        <div class="panel-head"><h3>利润统计</h3></div>
        <div class="p-row"><span>当日</span><span class="mono">¥ {{ profit.today.toFixed(2) }}</span></div>
        <div class="p-row"><span>近一周</span><span class="mono">¥ {{ profit.week.toFixed(2) }}</span></div>
        <div class="p-row"><span>近一月</span><span class="mono">¥ {{ profit.month.toFixed(2) }}</span></div>
        <div class="p-row"><span>本年</span><span class="mono green">¥ {{ profit.year.toFixed(2) }}</span></div>
      </div>
    </div>

    <!-- 商品销售排行 -->
    <div class="panel" style="margin-top:16px">
      <div class="panel-head"><h3>商品销售排行</h3></div>
      <table class="tbl">
        <thead>
          <tr><th>商品</th><th class="r">销量</th><th class="r">销售额</th><th class="r">利润</th></tr>
        </thead>
        <tbody>
          <tr v-if="!ranking.length"><td colspan="4" class="empty">暂无排行数据</td></tr>
          <tr v-for="(r, i) in ranking" :key="i">
            <td>{{ r.name }}</td>
            <td class="mono r">{{ r.qty }}</td>
            <td class="mono r">¥{{ r.sale.toFixed(2) }}</td>
            <td class="mono r green">¥{{ r.profit.toFixed(2) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.reports { display: flex; flex-direction: column; }
.head-row { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.head-row h3 { margin: 0; font-size: 16px; }
.tabs { display: flex; gap: 4px; background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 3px; }
.tab { border: none; background: transparent; padding: 6px 16px; border-radius: 7px; font-size: 12px; color: var(--sub); cursor: pointer; }
.tab.active { background: var(--ink); color: #fff; font-weight: 600; }
.kpi { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }
.k { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; }
.k span { display: block; font-size: 12px; color: var(--sub); }
.k b { display: block; font-size: 20px; margin-top: 6px; font-weight: 700; }
.k em { display: block; font-style: normal; font-size: 11px; margin-top: 4px; color: var(--muted); }
.k em.up { color: var(--green); }
.k em.down { color: var(--red); }
.two { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; }
.panel { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 18px; }
.panel-head { margin-bottom: 12px; }
.panel-head h3 { margin: 0; font-size: 14px; }
.chart { display: flex; align-items: flex-end; gap: 4px; height: 170px; padding-top: 10px; overflow-x: auto; }
.bar-wrap { flex: 1 0 20px; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; min-width: 0; }
.bar { width: 100%; max-width: 34px; background: #22262c; border-radius: 4px 4px 0 0; transition: height .3s; }
.bar-label { font-size: 10px; color: var(--muted); margin-top: 6px; white-space: nowrap; }
.p-row { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 13px; }
.p-row:last-child { border-bottom: none; }
.green { color: var(--green); }
.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tbl th { text-align: left; background: #F7F8FA; color: var(--sub); font-weight: 500; padding: 8px; }
.tbl td { padding: 9px 8px; border-bottom: 1px solid var(--line); }
.tbl .r { text-align: right; }
.empty { text-align: center; color: var(--muted); padding: 20px 0; }
.banner { margin-bottom: 12px; font-size: 12px; padding: 9px 12px; border-radius: 8px; }
.banner.red { background: #FFF1F0; color: var(--red); border: 1px solid #FFD4D4; }
</style>
