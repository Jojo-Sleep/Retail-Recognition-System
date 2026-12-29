<script setup lang="ts">
import { useRoute } from 'vue-router'
import ToastHost from './components/ToastHost.vue'
const route = useRoute()
const navs = [
  {path: '/', label: '结算台'},
  {path: '/products', label: '商品管理'},
  {path: '/reports', label: '经营报表'},
  {path: '/history', label: '历史账单'},
]
function isActive(p: string){
  if(p ==='/') return route.path === '/' || route.path === '/upload'
  return route.path.startsWith(p)
}
</script>

<template>
  <header class="topbar">
    <div class="brand"><span class="logo">识</span><span>识结 · 智能结算</span></div>
    <nav class="nav">
      <RouterLink v-for="n in navs" :key="n.path" :to="n.path"
                  class="nav-item" :class="{ active: isActive(n.path) }">
        {{ n.label }}
      </RouterLink>
    </nav>
    <div class="shop">朝阳路店 · 收银员 02</div>
  </header>
  <main class="page">
    <RouterView />
  </main>
  <ToastHost />
</template>
