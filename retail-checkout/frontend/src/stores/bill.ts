import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '../api'

export const useBillStore = defineStore('bill', () => {
    const billId = ref<number | null>(Number(localStorage.getItem('billId')) || null)
    const billNo = ref('')
    const items = ref<any[]>([])
    const loading = ref(false)
    let creating: Promise<void> | null = null

    const total = computed(() => items.value.reduce((s, i) => s + i.subtotal, 0))
    const count = computed(() => items.value.reduce((s, i) => s + i.quantity, 0))

    function resetBill() {
        localStorage.removeItem('billId')
        billId.value = null
        billNo.value = ''
        items.value = []
    }

    async function ensureBill() {
        if (billId.value) return
        // 并发调用只创建一张账单
        if (!creating) {
            creating = api.post('/bills')
                .then(({ data }) => {
                    billId.value = data.data.id
                    billNo.value = data.data.bill_no
                    localStorage.setItem('billId', String(data.data.id))
                })
                .finally(() => { creating = null })
        }
        return creating
    }

    async function load() {
        if (!billId.value) return
        loading.value = true
        try {
            const { data } = await api.get(`/bills/${billId.value}`)
            if (data.data.status === 'paid') {
                // 已结算账单不再可编辑，清掉本地引用
                resetBill()
                return
            }
            items.value = data.data.items
            billNo.value = data.data.bill_no
        } catch (e: any) {
            const status = e?.response?.status
            const code = e?.response?.data?.code
            // 仅在确认账单不存在时清理；网络异常/5xx 保留 billId，下次操作自动重试
            if (status === 404 || code === 1003) resetBill()
            else console.error('[bill.load] 加载失败，保留本地账单引用', e)
        } finally {
            loading.value = false
        }
    }

    async function addProduct(productId: number, qty = 1) {
        await ensureBill()
        await api.post(`/bills/${billId.value}/items`, {
            product_id: productId,
            quantity: qty
        })
        await load()
    }

    async function setQty(itemId: number, qty: number) {
        if (qty < 1) return
        await api.patch(`/bills/items/${itemId}`, {
            quantity: qty
        })
        await load()
    }

    async function removeItem(itemId: number) {
        await api.delete(`/bills/items/${itemId}`)
        await load()
    }

    // 取消账单：作废当前未结算账单，下次识别重新开单
    async function cancelBill() {
        if (billId.value) {
            await api.delete(`/bills/${billId.value}`)
        }
        resetBill()
    }

    async function checkout(payment: string) {
        await api.post(`/bills/${billId.value}/checkout`, {
            payment_method: payment
        })
        resetBill()
    }

    return {billId, billNo, items, loading, total, count, load, addProduct, setQty, removeItem, cancelBill, checkout}
})
