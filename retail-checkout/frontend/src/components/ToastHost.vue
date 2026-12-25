<script setup lang="ts">
import { toasts, removeToast } from '../composables/useToast'
</script>

<template>
  <Teleport to="body">
    <div class="toast-host" aria-live="polite" aria-atomic="false">
      <TransitionGroup name="toast">
        <div v-for="t in toasts" :key="t.id" class="toast" :class="t.type" role="status"
             @click="removeToast(t.id)">
          <span class="ico" aria-hidden="true">
            <svg v-if="t.type === 'success'" viewBox="0 0 24 24" width="16" height="16" fill="none"
                 stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M20 6L9 17l-5-5" />
            </svg>
            <svg v-else-if="t.type === 'error'" viewBox="0 0 24 24" width="16" height="16" fill="none"
                 stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 7.5v5.5" />
              <path d="M12 16.5v.01" />
            </svg>
            <svg v-else viewBox="0 0 24 24" width="16" height="16" fill="none"
                 stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 11v5" />
              <path d="M12 8v.01" />
            </svg>
          </span>
          <span class="msg">{{ t.message }}</span>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-host {
  position: fixed; top: 72px; left: 50%; transform: translateX(-50%);
  z-index: 200; display: flex; flex-direction: column; align-items: center;
  gap: 8px; max-width: calc(100vw - 32px); pointer-events: none;
}
.toast {
  pointer-events: auto; cursor: pointer;
  display: flex; align-items: center; gap: 8px;
  max-width: min(520px, calc(100vw - 32px));
  padding: 10px 16px; border-radius: 10px;
  background: #fff; border: 1px solid var(--line);
  box-shadow: 0 8px 28px rgba(17, 19, 24, .14);
  color: var(--ink); font-size: 13px; line-height: 1.5;
}
.toast.success { border-color: #C6F3DF; }
.toast.success .ico { color: var(--green); }
.toast.error { border-color: #FFD4D4; }
.toast.error .ico { color: var(--red); }
.toast.info .ico { color: var(--sub); }
.ico { display: inline-flex; flex: 0 0 auto; }
.msg { word-break: break-word; }
.toast-enter-active, .toast-leave-active { transition: opacity .18s ease, transform .18s ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translateY(-8px); }
</style>
