import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '../api'

export const useBillStore = defineStore('bill', () => {
    const billId = ref<number | null>(Number(localStorage.getItem('billId')) || null)
    const billNo = ref('')
    const items = ref<any[]>([])
    const loading = ref(false)

    const total = computed(() => items.value.reduce((s, i) => s + i.subtotal, 0))
    const count = computed(() => items.value.reduce((s, i) => s + i.quantity, 0))

    async function ensureBill(){
        if(billId.value) return
        const { data } = await api.post('/bills')
        billId.value = data.data.id
        billNo.value = data.data.bill_no
        localStorage.setItem('billId', String(data.data.id))
    }

    async function load() {
        if (!billId.value) return
        loading.value = true
        try {
            const { data } = await api.get(`/bills/${billId.value}`)
            items.value = data.data.items
            billNo.value = data.data.bill_no
        } catch {
            // 账单不存在，清掉本地记录
            localStorage.removeItem('billId')
            billId.value = null
            items.value = []
        } finally{
            loading.value = false
        }
    }

    async function addProduct(productId: number, qty = 1){
        await ensureBill()
        await api.post(`/bills/${billId.value}/items`, {
            product_id: productId,
            quantity: qty
        })
        await load()
    }

    async function setQty(itemId: number, qty: number){
        if (qty < 1) return
        await api.patch(`/bills/items/${itemId}`, {
            quantity: qty
        })
        await load()
    }

    async function removeItem(itemId: number){
        await api.delete(`/bills/items/${itemId}`)
        await load()
    }

    async function checkout(payment: string){
        await api.post(`/bills/${billId.value}/checkout`, {
            payment_method: payment
        })
        localStorage.removeItem('billId')
        billId.value = null
        items.value = []
        billNo.value = ''
    }

    return {billId, billNo, items, loading, total, count, load, addProduct, setQty, removeItem, checkout}
})

