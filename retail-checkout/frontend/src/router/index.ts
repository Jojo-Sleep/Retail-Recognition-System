import { createRouter, createWebHistory } from 'vue-router'
import CheckoutView from '../views/CheckoutView.vue'
import UploadView from '../views/UploadView.vue'
import ProductsView from '../views/ProductsView.vue'
import ReportsView from '../views/ReportsView.vue'

export default createRouter({
    history: createWebHistory(),
    routes: [
        {path: '/', name: 'checkout', component: CheckoutView},
        {path: '/upload', name: 'upload', component: UploadView},
        {path: '/products', name: 'products', component: ProductsView},
        {path: '/reports', name: 'reports', component: ReportsView}
    ]
})
