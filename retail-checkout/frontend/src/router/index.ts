import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
    history: createWebHistory(),
    routes: [
        {path: '/', name: 'checkout', component: () => import('../views/CheckoutView.vue')},
        {path: '/upload', name: 'upload', component: () => import('../views/UploadView.vue')},
        {path: '/products', name: 'products', component: () => import('../views/ProductsView.vue')},
        {path: '/history', name: 'history', component: () => import('../views/HistoryView.vue')},
        {path: '/reports', name: 'reports', component: () => import('../views/ReportsView.vue')},
        {path: '/:pathMatch(.*)*', redirect: '/'}
    ]
})
