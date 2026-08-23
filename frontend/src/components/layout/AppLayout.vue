<script setup>
import AppNavbar from './AppNavbar.vue'
</script>

<template>
  <div class="d-flex flex-column min-vh-100">
    <AppNavbar />
    <main class="container py-4 flex-grow-1">
      <slot />
    </main>
  </div>
</template>
